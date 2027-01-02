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
    sys.modules["lint_policy"] = module("lint_policy")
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


class LintPolicyTests(unittest.TestCase):
    def setUp(self):
        self.policy = upgrade.build.lint_policy
        self.original = (ANDROID.parents[1] / self.policy.METADATA).read_bytes()
        self.policy.preflight.cache_clear()
        self.addCleanup(self.policy.preflight.cache_clear)

    def test_exact_extension_and_no_repin(self):
        from xml.etree import ElementTree

        def pins(xml):
            return {(c.get("group"), c.get("name"), c.get("version"), a.get("name"), h.get("value"))
                    for c in ElementTree.fromstring(xml).findall(".//{*}component")
                    for a in c.findall("{*}artifact") for h in a.findall("{*}sha256")}

        policy = self.policy
        result = policy.extended(self.original)
        old, new = pins(self.original), pins(result)
        expected = {(group, name, policy.GAV[name][2], f"{name}-{policy.GAV[name][2]}.{ext}", digest)
                    for name, (group, pom, jar) in policy.INPUTS.items()
                    for ext, digest in (("pom", pom), ("jar", jar))}
        self.assertEqual(len(expected), 20)
        self.assertEqual(len(new - old), 19)
        self.assertEqual(new, old | expected)
        self.assertNotIn(b"groovy-bom", result)
        self.assertIn(b"groovy-3.0.22.jar", result)
        for invalid in (self.original + b" ", result):
            with self.assertRaises(ValueError):
                policy.extended(invalid)

    def test_no_write_on_failure_and_recheck_after_build(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work).resolve()
            path = root / self.policy.METADATA
            path.parent.mkdir(parents=True)
            path.write_bytes(self.original)
            with patch.object(self.policy, "preflight", side_effect=ValueError):
                with self.assertRaises(ValueError):
                    self.policy.install(root)
            self.assertEqual(path.read_bytes(), self.original)
            with patch.object(self.policy, "preflight", return_value=True):
                self.policy.install(root)
            upgrade.build.unchanged({path: self.policy.EFFECTIVE})
            path.write_bytes(self.original)
            with self.assertRaises(ValueError):
                upgrade.build.unchanged({path: self.policy.EFFECTIVE})

    def test_closed_pom_graph(self):
        raw = (b'<project xmlns="http://maven.apache.org/POM/4.0.0"><groupId>com.android.tools</groupId>'
               b'<artifactId>play-sdk-proto</artifactId><version>32.1.1</version><dependencies><dependency>'
               b'<groupId>com.google.protobuf</groupId><artifactId>protobuf-java</artifactId>'
               b'<version>3.25.5</version><scope>runtime</scope></dependency></dependencies></project>')
        self.policy.check_pom("play-sdk-proto", raw)
        for value in (b"3.25.5", b"32.1.1", b"runtime", b"protobuf-java", b"com.google.protobuf"):
            with self.assertRaises(ValueError):
                self.policy.check_pom("play-sdk-proto", raw.replace(value, b"other"))
        seen, pending = set(), ["lint-gradle"]
        while pending:
            name = pending.pop()
            if name not in seen:
                seen.add(name)
                for group in self.policy.EDGES.get(name, ()):
                    pending.extend(group.split())
        self.assertEqual(seen, set(self.policy.GAV))

    def test_redirect_missing_checksum_and_foreign_host_rejected(self):
        policy = self.policy
        with patch.object(policy.http.client, "HTTPSConnection") as client:
            response = client.return_value.getresponse.return_value.__enter__.return_value
            for status, suffix in ((302, ""), (404, ".sha256"), (500, ".sha512")):
                response.status = status
                with self.assertRaises(ValueError):
                    policy.fetch("lint", "jar", suffix, bytes)
            self.assertEqual(client.call_args.args, ("dl.google.com",))
            self.assertEqual(client.return_value.request.call_args.args, (
                "GET", "/dl/android/maven2/com/android/tools/lint/lint/32.1.1/lint-32.1.1.jar.sha512"))
            client.reset_mock()
            with self.assertRaises(ValueError):
                policy.fetch("../foreign", "jar", "", bytes)
            client.assert_not_called()

    def test_mismatch_and_non_mandatory_sidecars(self):
        policy = self.policy
        raw = b"synthetic"
        digest = hashlib.sha256(raw).hexdigest()

        def read(name, ext, suffix, consume):
            if suffix not in ("", ".sha256", fault):
                return False
            consume(b"bad" if suffix == fault else digest.encode() if suffix else raw)
            return True

        with patch.dict(policy.INPUTS, {"lint": ("com.android.tools.lint", "unused", digest)}), \
                patch.object(policy, "fetch", side_effect=read):
            for fault in ("", ".sha256", ".sha512", ".md5", ".sha1"):
                with self.assertRaises(ValueError):
                    policy.verify_file("lint", "jar")
            fault = None
            policy.verify_file("lint", "jar")

    def test_evidence_rejects_conflicting_groovy_bytes(self):
        evidence = module("lint_evidence")
        with tempfile.TemporaryDirectory() as work:
            root = Path(work).resolve()
            raw = b"synthetic"
            gav = self.policy.GAV["groovy"]
            slot = root.joinpath("caches/modules-2/files-2.1", *gav, hashlib.sha1(raw).hexdigest())
            slot.mkdir(parents=True)
            (slot / "groovy-3.0.22.pom").write_bytes(raw)
            rows = list(evidence.observations(root, self.policy.extended(self.original), self.policy.GAV.values()))
            self.assertEqual(rows, [("CONFLICT", ":".join(gav), "groovy-3.0.22.pom",
                                     hashlib.sha256(raw).hexdigest())])

    def test_only_groovy_uses_central_and_requires_all_checksums(self):
        policy = self.policy
        with patch.object(policy.http.client, "HTTPSConnection") as client:
            response = client.return_value.getresponse.return_value.__enter__.return_value
            for status in (301, 404, 500):
                response.status = status
                with self.assertRaises(ValueError):
                    policy.fetch("groovy", "jar", ".sha512", bytes)
                self.assertEqual(client.call_args.args, ("repo.maven.apache.org",))
                self.assertEqual(client.return_value.request.call_args.args, (
                    "GET", "/maven2/org/codehaus/groovy/groovy/3.0.22/groovy-3.0.22.jar.sha512"))
            client.reset_mock()
            for name in ("groovy-bom", "jansi", "../groovy"):
                with self.assertRaises(ValueError):
                    policy.fetch(name, "pom", "", bytes)
            client.assert_not_called()

    def test_groovy_optional_edges_and_no_bom(self):
        edges = "".join(f"<dependency><groupId>{g}</groupId><artifactId>{a}</artifactId>"
                        f"<version>{v}</version><scope>runtime</scope><optional>true</optional></dependency>"
                        for g, a, v in self.policy.OPTIONAL)
        raw = ('<project xmlns="http://maven.apache.org/POM/4.0.0"><groupId>org.codehaus.groovy</groupId>'
               '<artifactId>groovy</artifactId><version>3.0.22</version><packaging>jar</packaging>'
               f'<dependencies>{edges}</dependencies></project>').encode()
        self.policy.check_pom("groovy", raw)
        for invalid in (raw.replace(b"true", b"false"), raw.replace(b"runtime", b"import"),
                        raw.replace(b"3.0.22", b"3.0.23"),
                        raw.replace(b"</project>", b"<dependencyManagement/></project>"),
                        raw.replace(b"</project>", b"<parent/></project>")):
            with self.assertRaises(ValueError):
                self.policy.check_pom("groovy", invalid)
