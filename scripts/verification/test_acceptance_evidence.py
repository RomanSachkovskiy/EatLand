"""Synthetic regressions for final evidence, native products and job outputs."""
import base64
import hashlib
import json
import os
import runpy
import shutil
import subprocess
from pathlib import Path
import struct
import sys
import tempfile
import unittest
import zipfile
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ci"))
import gate
import products
import transfer
import wire


def elf(abi):
    elf_class, machine = products.ELF_TARGETS[abi]
    is_32 = elf_class == 1
    header_size, entry_size = (52, 32) if is_32 else (64, 56)
    data = bytearray(header_size + entry_size + 8)
    data[:7] = b"\x7fELF" + bytes((elf_class, 1, 1))
    struct.pack_into("<HHI", data, 16, 3, machine, 1)
    struct.pack_into("<I" if is_32 else "<Q", data, 28 if is_32 else 32, header_size)
    struct.pack_into("<HHH", data, 40 if is_32 else 52, header_size, entry_size, 1)
    if is_32:
        struct.pack_into("<IIIIIIII", data, header_size, 1, 0, 0, 0, len(data), len(data), 5, 4096)
    else:
        struct.pack_into("<IIQQQQQQ", data, header_size, 1, 5, 0, 0, 0, len(data), len(data), 4096)
    data[-8:] = b"PT_LOAD!"
    return bytes(data)


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.runtime = self.root / "runtime"
        self.audit = self.root / "audit"
        self.current = dict(transfer.VARIANT, kind="apk", producer="android", sha="a"*40, tree="b"*40,
                            run_id="17", run_attempt="1", repository="owner/repo", ref="refs/heads/main")
        for folder in (self.runtime, self.audit):
            folder.mkdir()
            (folder / "provenance.txt").write_text(
                f"sha={'a'*40}\ntree={'b'*40}\nrun=17\nattempt=1\nevent=push\narch=x86_64\nrunner=Linux\nimage_os=ubuntu24\nimage_version=synthetic\n")
        name = transfer.apk_name(self.current)
        self.receipt = dict(id="99", sha256="d"*64)
        self.runtime_data = {
            "apk-transport.json": json.dumps(dict(self.receipt, name="eatland-android-17-1")),
            "versions.txt": "synthetic versions\n",
            "kvm.txt": "KVM character device accessible to runner user.\n0\n",
            "checks.tsv": "".join(f"{check}\tPASS\n" for check in sorted(gate.RUNTIME_CHECKS)),
            "execution.txt": ("stage=complete\nexit=0\nscenarios=1\nchecks_passed=8\n"
                              "boot_timeout_seconds=240\nui_timeout_seconds=75\n"
                              "observation_seconds=15\nobserved_nanoseconds=15000000001\n"),
            "result.txt": "PASS\n", "install.txt": "install_exit=0\nSuccess\n",
            "launch.txt": "launch_exit=0\nStatus: ok\nActivity: eatland.client/.MainActivity\n",
            "ui.txt": "EatLand\nBackend unavailable\n",
            "apk-identity.txt": "eatland.client\neatland.client.MainActivity\nandroid.permission.INTERNET\n",
            "logcat-summary.txt": "am_crash: 0 matching lines\nam_anr: 0 matching lines\ncrash_buffer: 0 matching lines\n",
            "apk.sha256": f"{'c'*64}  /tmp/{name}\n",
            "apk-manifest.json": json.dumps(dict(self.current, files={name: "c"*64}, apk_bytes=200)),
        }
        for name, value in self.runtime_data.items():
            (self.runtime / name).write_text(value)
        self.sent = transfer.digest(self.runtime / "apk-manifest.json")
        self.graph_seals = {}
        maven = dict(ecosystem="Maven", name="org.example:library", version="1.0")
        for kind, names in transfer.FILES.items():
            for name in names:
                graph = ([maven] if kind != "pub" else
                         {"packages": [dict(source="hosted", name="dio", version="1.0")]})
                (self.audit / name).write_text(json.dumps(graph))
            record = {key: value for key, value in self.current.items() if key not in transfer.VARIANT}
            record.update(kind=kind, producer=transfer.PRODUCER[kind],
                          files={name: transfer.digest(self.audit / name) for name in names})
            path = self.audit / (kind + ".json")
            path.write_text(json.dumps(record))
            self.graph_seals[kind] = transfer.digest(path)
        coords = [maven, dict(ecosystem="Pub", name="dio", version="1.0")]
        self.report = dict(status="clear", source="https://api.osv.dev/v1/querybatch", error=None,
                           findings=0, incomplete_count=0, query_count=2, response_count=2,
                           batches_requested=1, queries=coords, responses=[dict(q, advisories=[]) for q in coords],
                           started_utc="2026-01-01T10:00:00+00:00", finished_utc="2026-01-01T10:00:01+00:00")
        self.inventory = self.root / "inventory.md"
        self.inventory.write_text("| Maven | `org.example:library` | `1.0` | A | B |\n| Pub | `dio` | `1.0` | A | B |\n")

    def verify(self, reseal=True):
        if reseal:
            for folder in (self.runtime, self.audit):
                (folder / "SHA256SUMS").write_text("".join(
                    f"{transfer.digest(p)}  ./{p.name}\n" for p in sorted(folder.iterdir()) if p.name != "SHA256SUMS"))
        return gate.evidence(self.root, self.current, self.sent, self.graph_seals, "push", self.receipt, self.inventory)

    def test_runtime_rejects_bad_assertions_and_conflicting_evidence(self):
        path = self.audit / "osv.json"
        path.write_text(json.dumps(self.report))
        self.assertEqual(self.verify(), 200)
        for name, replacement in (
            ("checks.tsv", "".join(f"fabricated-{i}\tPASS\n" for i in range(8))),
            ("checks.tsv", "cleanup\tPASS\n" * 8),
            ("checks.tsv", self.runtime_data["checks.tsv"].replace("cleanup\tPASS\n", "")),
            ("execution.txt", self.runtime_data["execution.txt"].replace("exit=0", "exit=1")),
            ("execution.txt", self.runtime_data["execution.txt"].replace("15000000001", "14999999999")),
            ("logcat-summary.txt", self.runtime_data["logcat-summary.txt"].replace("am_anr: 0", "am_anr: 1")),
            ("logcat-summary.txt", self.runtime_data["logcat-summary.txt"].replace("am_crash: 0", "am_crash: 1")),
            ("apk-transport.json", self.runtime_data["apk-transport.json"].replace('"99"', '"98"')),
            ("apk.sha256", self.runtime_data["apk.sha256"].replace("c"*64, "d"*64)),
            ("apk-manifest.json", self.runtime_data["apk-manifest.json"].replace('"17"', '"18"')),
        ):
            with self.subTest(name=name):
                (self.runtime / name).write_text(replacement)
                with self.assertRaises(ValueError):
                    self.verify()
                (self.runtime / name).write_text(self.runtime_data[name])
        self.assertEqual(self.verify(), 200)
        (self.runtime / "ui.txt").unlink()
        with self.assertRaises(ValueError):
            self.verify(reseal=False)

    def test_audit_rejects_contradictions_and_unbound_graphs(self):
        path = self.audit / "osv.json"
        path.write_text(json.dumps(self.report))
        self.assertEqual(self.verify(), 200)
        for changes in (dict(findings=1), dict(incomplete_count=1), dict(error="network"),
                        dict(queries=self.report["queries"][:1]), dict(responses=[]),
                        dict(responses=self.report["responses"][::-1]),
                        dict(responses=[dict(self.report["responses"][0], advisories=["sample"]),
                                        self.report["responses"][1]]),
                        dict(finished_utc="2026-01-01T09:00:00+00:00")):
            with self.subTest(changes=changes):
                path.write_text(json.dumps(dict(self.report, **changes)))
                with self.assertRaises(ValueError):
                    self.verify()
        path.write_text(json.dumps(self.report))
        graph = self.audit / "flutter-dependencies.json"
        original = graph.read_bytes()
        graph.write_bytes(original.replace(b'1.0', b'2.0'))
        with self.assertRaises(ValueError):
            self.verify()
        graph.write_bytes(original)
        self.inventory.write_text("")
        with self.assertRaises(ValueError):
            self.verify()

    def test_apk_rejects_invalid_native_payloads(self):
        path = self.root / "build.apk"
        files = {f"lib/{abi}/libflutter.so": elf(abi) for abi in products.ABIS}
        files.update({"AndroidManifest.xml": b"fixture", "classes.dex": b"fixture"})

        def write(entries):
            with zipfile.ZipFile(path, "w") as archive:
                for name, contents in entries.items():
                    archive.writestr(name, contents)

        write(files)
        self.assertEqual(products.inspect_apk(path, products.ABIS), path.stat().st_size)
        name = "lib/arm64-v8a/libflutter.so"
        for changes in ({name: b""}, {name: b"x"*70}, {name: elf("x86_64")},
                        {"lib/armeabi-v7a/additional.so": elf("arm64-v8a")}):
            write(dict(files, **changes))
            with self.assertRaises(ValueError):
                products.inspect_apk(path, products.ABIS)
        write({key: value for key, value in files.items() if key != name})
        with self.assertRaises(ValueError):
            products.inspect_apk(path, products.ABIS)
        path.write_bytes(path.read_bytes()[:-25])
        with self.assertRaises(zipfile.BadZipFile):
            products.inspect_apk(path, products.ABIS)

    def test_elf_rejects_malformed_program_headers(self):
        for abi in products.ABIS:
            data = elf(abi)
            products.native_library(data, abi)
            is_32 = products.ELF_TARGETS[abi][0] == 1
            header_size = 52 if is_32 else 64
            number_offset = 44 if is_32 else 56
            ph_offset = 28 if is_32 else 32
            format_offset = "<I" if is_32 else "<Q"
            for change in (
                (number_offset, "<H", 0), (number_offset, "<H", 0xFFFF),
                (ph_offset, format_offset, len(data)), (number_offset - 2, "<H", 1),
                (header_size, "<I", 0),  # no PT_LOAD
                (header_size + (4 if is_32 else 8), format_offset, len(data)),  # bad file offset
                (header_size + (16 if is_32 else 32), format_offset, len(data) + 1),  # bad file size
                (header_size + (16 if is_32 else 32), format_offset, 0),  # no file-backed load
                (header_size + (20 if is_32 else 40), format_offset, 1),  # memory smaller than file
            ):
                damaged = bytearray(data)
                struct.pack_into(change[1], damaged, change[0], change[2])
                with self.subTest(abi=abi, change=change), self.assertRaises(ValueError):
                    products.native_library(damaged, abi)
            with self.subTest(abi=abi, case="header only"), self.assertRaises(ValueError):
                products.native_library(data[:header_size] + b"\0" * 8, abi)

    def test_wire_rejects_bad_payload_before_creating_output(self):
        output = self.root / "out"
        for raw in (b'{"file":"hello","file":"duplicate"}', b'{"a":"b","a/c":"d"}',
                    b'{"folder\\\\file":"x"}', b'{"x":3}', b'{"x":"\\u0000","\\u0000":"x"}'):
            payload = base64.b64encode(zlib.compress(raw)).decode()
            with self.assertRaises(ValueError):
                wire.unpack(output, payload, hashlib.sha256(payload.encode()).hexdigest())
            self.assertFalse(output.exists())
        payload = base64.b64encode(zlib.compress(b'{"file":"hello"}')[:-1]).decode()
        with self.assertRaises(ValueError):
            wire.unpack(output, payload, hashlib.sha256(payload.encode()).hexdigest())
        for payload in ("", "A" * (wire.LIMIT + 1)):
            with self.assertRaises(ValueError):
                wire.unpack(output, payload, hashlib.sha256(payload.encode()).hexdigest())


    def test_wire_fits_one_linux_environment_string(self):
        value = "A" * wire.LIMIT
        command = [sys.executable, "-c", "import os; assert len(os.environ['PAYLOAD']) == 110000"]
        subprocess.run(command, env={"PAYLOAD": value}, check=True)
        self.assertLess(len(value.encode("utf-16-le")), 1024 * 1024)

    def test_install_rejects_successful_download_with_wrong_digest(self):
        stage = self.root / "install"
        (stage / "scripts/ci").mkdir(parents=True)
        setup = stage / "scripts/setup-ci"
        shutil.copyfile(gate.AUDIT_SCRIPT.parents[1] / "setup-ci", setup)
        (stage / "scripts/ci/download.py").write_text(
            "from pathlib import Path\nimport sys\nPath(sys.argv[2]).write_bytes(b'wrong archive')\n")
        runner = stage / "runner"
        (runner / "archives").mkdir(parents=True)
        child_environment = dict(os.environ, GITHUB_ACTIONS="true", RUNNER_TEMP=str(runner))
        for key in ("EATLAND_SIGNING_BUNDLE_V1", "MOON_SIGNING_BUNDLE_V1"):
            child_environment.pop(key, None)
        result = subprocess.run(["bash", str(setup), "generator"], cwd=stage, env=child_environment,
                                capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("FAILED", result.stdout)
        self.assertEqual(list((stage / ".toolchains").iterdir()), [])
        self.assertEqual(list((runner / "archives").iterdir()), [])

    def test_maven_profile_reuses_only_verified_generator_cache(self):
        stage = self.root / "install"
        (stage / "scripts").mkdir(parents=True)
        setup = stage / "scripts/setup-ci"
        content = b"synthetic generator jar"
        checksum = hashlib.sha256(content).hexdigest()
        reviewed = "5790e99b92fb0d3c423aebe524222fbb7b835e7088bafcc4f241f93f73845b00"
        setup.write_text((gate.AUDIT_SCRIPT.parents[1] / "setup-ci").read_text().replace(reviewed, checksum))
        runner = stage / "runner"
        cache = runner / "archives" / checksum
        cache.parent.mkdir(parents=True)
        cache.write_bytes(content)
        env = dict(os.environ, GITHUB_ACTIONS="true", RUNNER_TEMP=str(runner), PROFILE="maven")
        for key in ("EATLAND_SIGNING_BUNDLE_V1", "MOON_SIGNING_BUNDLE_V1"):
            env.pop(key, None)
        command = ["bash", str(setup), "generator"]
        installed = stage / ".toolchains/openapi-generator.jar"
        # No downloader in the fixture. A hit can succeed only by using the exact cache bytes.
        subprocess.run(command, cwd=stage, env=env, capture_output=True, check=True)
        self.assertEqual(installed.read_bytes(), content)
        installed.unlink()
        result = subprocess.run(command, cwd=stage, env=dict(env, PROFILE="cold"), capture_output=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(installed.exists())
        cache.write_bytes(b"corrupt")
        result = subprocess.run(command, cwd=stage, env=env, capture_output=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(installed.exists())


    def test_offline_verifier_rejects_apk_variant_and_binding(self):
        verify_android = runpy.run_path(str(gate.AUDIT_SCRIPT.with_name("verify-delivery.py")))["verify_android"]
        folder = self.root / "android-product"
        folder.mkdir()
        binding = dict(sha="a"*40, tree="b"*40, run_id="17", run_attempt="1",
                       repository="owner/repo", ref="refs/heads/main", branch="main",
                       workflow_ref="owner/repo/.github/workflows/checks.yml@refs/heads/main")
        expected = transfer.provenance("apk", binding)
        apk = folder / transfer.apk_name(expected)
        with zipfile.ZipFile(apk, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for abi in products.ABIS:
                archive.writestr(f"lib/{abi}/libflutter.so", elf(abi))
            archive.writestr("classes.dex", "fixture")
            archive.writestr("AndroidManifest.xml", "fixture")
        seal = folder / "manifest.json"
        seal.write_bytes(transfer.manifest(folder, "apk", expected))
        _, digest, size = verify_android(folder, binding)
        self.assertEqual((digest, size), (transfer.digest(seal), apk.stat().st_size))
        for change in (dict(variant="release"), dict(abi=["x86_64"]), dict(producer="other"),
                       dict(kind="web"), dict(branch="wrong"), dict(workflow_ref="wrong"),
                       dict(run_attempt="2"), dict(defines={"EATLAND_API_ORIGIN": "wrong"})):
            with self.subTest(change=change):
                seal.write_bytes(transfer.manifest(folder, "apk", dict(expected, **change)))
                with self.assertRaises(ValueError):
                    verify_android(folder, binding)

    def test_evidence_checksums_ignore_order_but_reject_duplicates(self):
        folder = self.root / "unordered"
        folder.mkdir()
        for name in ("b", "A"):
            (folder / name).write_text(name)
        sums = folder / "SHA256SUMS"
        records = [f"{transfer.digest(folder / name)}  ./{name}\n" for name in ("b", "A")]
        sums.write_text("".join(records))
        gate.check_sums(folder)
        sums.write_text("".join(records + records[:1]))
        with self.assertRaises(ValueError):
            gate.check_sums(folder)
