"""Independent fake ADB and synthetic inputs. No SDK, key generation or installation."""
import hashlib
import importlib.util
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ANDROID = Path(__file__).resolve().parents[1] / "android"


def module(name):
    spec = importlib.util.spec_from_file_location(name, ANDROID / (name + ".py"))
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


with patch.dict(sys.modules):
    sys.modules["release"] = module("release")
    sys.modules["build"] = module("build")
    upgrade = module("upgrade")


APP = "eatland.client"
PROBE = "eatland.probe"
USER = "Users:\n\tUserInfo{0:Owner:4c13} running"
PACKAGES = "pm list packages -u"
SESSION = ("1", "2026-04-04")
LISTING = "List of devices attached\nemulator-5554 device product:sdk model:AVD transport_id:7"


class Device:
    def __init__(self):
        self.state = {
            "getprop sys.boot_completed": "1",
            "getprop ro.kernel.qemu": "1",
            "getprop ro.boot.qemu": "1",
            "getprop ro.build.version.sdk": "36",
            "getprop ro.product.cpu.abi": "x86_64",
            "settings get global airplane_mode_on": "1",
            "settings get global wifi_on": "0",
            "settings get global boot_count": SESSION[0],
            "am get-current-user": "0",
            "pm list users": USER,
            "wm size": "Physical size: 1080x1920",
            "date +%F": SESSION[1],
        }
        self.calls = []
        self.files = {}
        self.fault = ""
        self.reads = 0

    def adb(self, operation, *args):
        if operation != "install":
            raise AssertionError(operation)
        path = args[-1]
        name = path.name.split("-")[0]
        self.calls.append((name, args[:-1]))
        self.files[PROBE if name == "probe" else APP] = name
        if name == "base" and self.fault == "reboot":
            self.state["settings get global boot_count"] = "2"
        return "Success"

    def shell(self, *args):
        cmd = " ".join(args)
        new = self.files.get(APP) == "candidate"
        if cmd in self.state:
            return self.state[cmd]
        if cmd == PACKAGES:
            return "package:android" + "".join("\npackage:" + p for p in self.files)
        if cmd.startswith("pm path "):
            return "package:/data/app/~~xyz==/" + args[-1] + "-abc==/base.apk"
        if args[0] == "sha256sum":
            name = self.files[APP if APP in args[1] else PROBE]
            payload = "wrong" if self.fault == name else name
            return hashlib.sha256(payload.encode()).hexdigest() + "  " + args[1]
        if cmd == "dumpsys package " + APP:
            return "versionCode=" + ("3" if new and self.fault != "version" else "2")
        if cmd == "pm list packages -U " + APP:
            return "package:" + APP + " uid:" + ("10002" if new and self.fault == "uid" else "10001")
        if cmd.startswith("am instrument"):
            self.reads += 1
            guest = "b" if new and self.fault == "scope" else "a"
            if self.reads >= 3 and self.fault == "late":
                guest = "b"
            data = "d" if new and self.fault == "data" else "c"
            return ("INSTRUMENTATION_RESULT: scope=" + guest * 64 +
                    "\nINSTRUMENTATION_RESULT: snapshot=" + data * 64 +
                    "\nINSTRUMENTATION_CODE: -1")
        if cmd.startswith(("am force-stop ", "wm dismiss-keyguard", "input keyevent ", "rm -f ")):
            return ""
        raise AssertionError(cmd)


class Upgrade(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.hashes = {}
        for name in ("probe", "base", "candidate"):
            (self.folder / (name + "-test.apk")).write_bytes(name.encode())
            self.hashes[name] = hashlib.sha256(name.encode()).hexdigest()

    def exercise(self, device):
        with patch.object(upgrade.build, "tools", return_value=self.folder), \
                patch.object(upgrade.release, "verify"), patch.object(upgrade.release, "inspect"), \
                patch.object(upgrade, "tool", return_value=b"package: name='eatland.probe'"), \
                patch.object(upgrade, "seed"), patch.object(upgrade, "verify_ui"):
            upgrade.exercise({"shell": device.shell, "adb": device.adb},
                             self.folder, self.hashes, "a" * 64, SESSION)

    def test_expected_three_installs(self):
        device = Device()
        self.exercise(device)
        self.assertEqual(device.calls, [("base", ()), ("probe", ()), ("candidate", ("-r",))])
        self.assertEqual(device.reads, 4)

    def test_fail_closed_before_first_install(self):
        for command, value in (
            (PACKAGES, ""), (PACKAGES, "Error: unavailable"),
            (PACKAGES, "package:android\nError: denied"),
            (PACKAGES, "package:other"), (PACKAGES, "package:android\npackage:" + APP),
            (PACKAGES, "package:android\npackage:" + PROBE),
            ("am get-current-user", "10"), ("pm list users", ""),
            ("pm list users", USER + "\nUserInfo{10:Guest:4}"),
            ("getprop sys.boot_completed", "0"), ("getprop ro.build.version.sdk", "35"),
            ("getprop ro.product.cpu.abi", "arm64-v8a"),
            ("settings get global airplane_mode_on", "0"),
            ("settings get global wifi_on", "1"), ("settings get global boot_count", "2"),
            ("date +%F", "2026-04-05"), ("wm size", "Physical size: 1080x1920\nOverride size: 720x1280"),
        ):
            device = Device()
            device.state[command] = value
            with self.subTest(command=command, value=value), self.assertRaises(ValueError):
                self.exercise(device)
            self.assertEqual(device.calls, [])
        device = Device()
        device.state.update({"getprop ro.kernel.qemu": "0", "getprop ro.boot.qemu": "0"})
        with self.assertRaises(ValueError):
            self.exercise(device)
        self.assertEqual(device.calls, [])

    def test_local_candidate_changed_before_base(self):
        device = Device()
        (self.folder / "candidate-test.apk").write_bytes(b"tamper")
        with self.assertRaises(ValueError):
            self.exercise(device)
        self.assertEqual(device.calls, [])

    def test_wrong_installed_bytes_reboot_or_mismatched_data(self):
        for fault, count in (("base", 1), ("probe", 2), ("candidate", 3), ("reboot", 1),
                             ("uid", 3), ("version", 3), ("scope", 3), ("data", 3), ("late", 3)):
            device = Device()
            device.fault = fault
            with self.subTest(fault=fault), self.assertRaises(ValueError):
                self.exercise(device)
            self.assertEqual(len(device.calls), count)

    def test_transport_and_apk_path(self):
        self.assertEqual(upgrade.transport(LISTING), "7")
        for value in ("", LISTING + "\nother device transport_id:8",
                      LISTING.replace("emulator-5554", "physical"), LISTING.replace(" device ", " offline ")):
            with self.assertRaises(ValueError):
                upgrade.transport(value)
        for path in ("", "package:/data/app/x/base.apk\npackage:/data/app/x/config.apk",
                     "package:/data/app/../base.apk", "package:/data/app/abc;cmd/base.apk"):
            device = Device()
            device.state["pm path " + APP] = path
            with self.assertRaises(ValueError):
                upgrade.installed(device.shell, APP, self.hashes["base"])


class BuildDiagnostics(unittest.TestCase):
    def test_release_failure_signals(self):
        for log, expected in (
            (b"Execution failed for task ':app:lintVitalAnalyzeRelease'.\n"
             b"Dependency verification failed for configuration ':app:lintClassPath'",
             {"task=lintVitalAnalyzeRelease", "hint=verification", "hint=lint", "hint=lint-runtime"}),
            (b"> Task :app:minifyReleaseWithR8 FAILED\nERROR: R8: Missing class com.google.android.play.core.X",
             {"task=minifyReleaseWithR8", "hint=r8", "hint=missing-class", "hint=play-core"}),
            (b"Could not determine the dependencies of task ':app:packageRelease'.\nNo lock state",
             {"task=packageRelease", "hint=locks"}),
            (b"Execution failed for task ':app:PRIVATE'.\nNo space left on device",
             {"task=unidentified", "hint=disk"}),
        ):
            with self.subTest(expected=expected):
                self.assertEqual(set(upgrade.build.hints(log)), expected)

    def test_child_cannot_inject_progress_or_workflow_commands(self):
        from contextlib import redirect_stdout
        from io import StringIO
        import subprocess

        payload = (b"::error::PRIVATE\nUPGRADE test-sign\nUNSIGNED " + b"a" * 40 + b" 2 " +
                   b"0" * 64 + b"\n<hierarchy>PRIVATE</hierarchy>\nBUILD task=packageRelease\n")
        for error, label in ((subprocess.CalledProcessError(1, "fake", payload), "exit"),
                             (subprocess.TimeoutExpired("fake", 1, payload), "timeout")):
            stream = StringIO()
            with patch.object(subprocess, "run", side_effect=error) as child, redirect_stdout(stream):
                with self.assertRaises(type(error)):
                    upgrade.build.run(".", "generate-sdks", "fake")
            self.assertEqual(child.call_args.kwargs["stdout"], subprocess.PIPE)
            self.assertEqual(child.call_args.kwargs["stderr"], subprocess.STDOUT)
            self.assertEqual(stream.getvalue(), f"BUILD generate-sdks\nBUILD {label}\n")


class LintEvidence(unittest.TestCase):
    def setUp(self):
        self.evidence = module("lint_evidence")
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.home = Path(temporary.name).resolve()
        self.directory = (self.home / "caches/modules-2/files-2.1/com.android.tools.lint"
                          / "lint-gradle/32.1.1")
        self.data = b"synthetic\n::error::not-a-command"
        slot = self.directory / hashlib.sha1(self.data).hexdigest()
        slot.mkdir(parents=True)
        self.path = slot / "lint-gradle-32.1.1.pom"
        self.path.write_bytes(self.data)

    def test_observation_never_grants_trust(self):
        sha = hashlib.sha256(self.data).hexdigest()
        key = ("com.android.tools.lint:lint-gradle:32.1.1", self.path.name, sha)
        metadata = ('<root><component group="com.android.tools.lint" name="lint-gradle" version="32.1.1">'
                    '<artifact name="lint-gradle-32.1.1.pom"><sha256 value="{}"/>'
                    '</artifact></component></root>')
        observe = self.evidence.observations
        self.assertEqual(list(observe(self.home, "<root/>")), [("UNPINNED", *key)])
        self.assertEqual(list(observe(self.home, metadata.format("0" * 64))), [("CONFLICT", *key)])
        self.assertEqual(list(observe(self.home, metadata.format(sha))), [])
        self.assertEqual(self.path.read_bytes(), self.data)

    def test_unrelated_files_links_and_false_cache_address(self):
        observe = self.evidence.observations
        self.path.rename(self.home / "unrelated")
        self.path.symlink_to(self.home / "unrelated")
        self.path.with_name("unexpected.jar").write_bytes(self.data)
        self.assertEqual(list(observe(self.home, "<root/>")), [])
        self.path.unlink()
        self.path.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            list(observe(self.home, "<root/>"))
