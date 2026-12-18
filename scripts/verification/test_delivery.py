"""Delivery and network failures, using synthetic data and no external network."""
import base64
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
import zipfile
import zlib

CI = Path(__file__).resolve().parents[1] / "ci"
sys.path.insert(0, str(CI))
import download
import gate
import products
import receive_apk
import resolve
import wire
import transfer


def checksum(value):
    return hashlib.sha256(value.encode()).hexdigest()


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def test_wire_roundtrip_and_tamper(self):
        (self.root / ".nested").mkdir()
        path = self.root / ".nested/example"
        path.write_bytes("Проверка\r\n".encode())
        payload = wire.pack(self.root)
        wire.unpack(self.root / "out", payload, checksum(payload))
        self.assertEqual((self.root / "out/.nested/example").read_bytes(), path.read_bytes())
        with self.assertRaises(ValueError):
            wire.unpack(self.root / "bad", payload, checksum("changed"))
        path.unlink()
        path.symlink_to("missing")
        with self.assertRaises(ValueError):
            wire.pack(self.root)

    def test_traversal_and_limits(self):
        for index, files in enumerate(({"../outside": "bad"}, {"/absolute": "bad"}, {"x": "a" * 4000001})):
            payload = base64.b64encode(zlib.compress(json.dumps(files).encode())).decode()
            with self.assertRaises(ValueError):
                wire.unpack(self.root / str(index), payload, checksum(payload))

    def test_throttling_and_timeout(self):
        target = self.root / "archive"
        def curl(command, **kwargs):
            self.assertEqual(command.count("=https"), 2)
            target.with_suffix(".headers").write_text("HTTP/2 429\r\nRetry-After: 6\r\n")
            return subprocess.CompletedProcess(command, 22, "429 0 1")
        with patch.object(download.subprocess, "run", side_effect=curl) as run, patch("time.sleep") as sleep:
            with self.assertRaises(RuntimeError):
                download.download("https://example.test/", target)
            self.assertEqual(run.call_count, 4)
            self.assertEqual(len(sleep.call_args_list), 3)
            self.assertGreaterEqual(sleep.call_args_list[0].args[0], 6)
        with patch.object(download.subprocess, "run", side_effect=[
            subprocess.CompletedProcess([], 28, "000 0 1"),
            subprocess.CompletedProcess([], 0, "200 1 1")
        ]), patch("time.sleep") as sleep:
            download.download("https://example.test/", target)
            sleep.assert_called_once()
        with self.assertRaises(TimeoutError):
            download.delay("Retry-After: 999", 0)

    def test_bom_retry_only_before_tasks(self):
        log = "Could not HEAD 'https://repo.maven.apache.org/maven2/example.pom'. Received status code 429"
        self.assertTrue(resolve.throttled(log))
        for bad in (log.replace("429", "403"), "> Task :test FAILED\n" + log, log + " checksum mismatch"):
            self.assertFalse(resolve.throttled(bad))

    def test_join_on_failure_and_cancel(self):
        for mode in ("failure", "cancel"):
            ready = self.root / mode
            done = self.root / (mode + "-done")
            child = ["bash", "-c", 'trap \'touch "$2"; exit 1\' TERM; touch "$1"; sleep 30',
                     "test", str(ready), str(done)]
            commands = [child]
            if mode == "failure":
                commands.append(["bash", "-c", 'until test -f "$1"; do sleep .01; done; exit 1',
                                 "test", str(ready)])
            code = ("import signal,parallel; signal.signal(signal.SIGTERM, parallel.cancel);"
                    f"parallel.run({commands!r})")
            with subprocess.Popen([sys.executable, "-c", code], cwd=CI) as supervisor:
                for _ in range(200):
                    if ready.exists():
                        break
                    time.sleep(.01)
                if mode == "cancel":
                    supervisor.terminate()
                self.assertNotEqual(supervisor.wait(timeout=8), 0)
                self.assertTrue(done.exists())

    def test_corrupt_apk_and_missing_engine(self):
        apk = self.root / "app.apk"
        apk.write_bytes(b"bad")
        with self.assertRaises(zipfile.BadZipFile):
            products.inspect_apk(apk, products.ABIS)
        with zipfile.ZipFile(apk, "w") as archive:
            archive.writestr("lib/x86_64/libflutter.so", b"fixture")
        with self.assertRaises(ValueError):
            products.inspect_apk(apk, products.ABIS)

    def test_missing_producer(self):
        record = dict(sha="a" * 40, run_id="1", run_attempt="1", repository="example/client")
        with patch.object(receive_apk, "api", side_effect=[{"artifacts": []}, {"jobs": []}]), \
                patch("time.monotonic", side_effect=[0, 0, 1, 1201]), patch("time.sleep"), \
                self.assertRaises(TimeoutError):
            receive_apk.receive(self.root, record)

    def test_evidence_from_another_attempt(self):
        for lane in ("audit", "runtime"):
            folder = self.root / lane
            folder.mkdir()
            (folder / "provenance.txt").write_text("sha=a\ntree=b\nrun=1\nattempt=1\nevent=push\n")
            (folder / "SHA256SUMS").write_text(
                f"{gate.digest(folder / 'provenance.txt')}  ./provenance.txt\n")
        current = dict(sha="a", tree="b", run_id="1", run_attempt="2")
        with self.assertRaisesRegex(ValueError, "another build"):
            gate.evidence(self.root, current, "unused", {}, "push", {})

    def test_secret_marker(self):
        variants = {
            "github-token": b"ghp_" + b"A" * 36,
            "github-fine-grained-token": b"github_pat_" + b"A" * 22 + b"_" + b"B" * 59,
            "telegram-bot-token": b"123456789:" + b"A" * 35,
            "private-key-header": b"-----BEGIN " + b"RSA PRIVATE KEY-----",
        }
        for rule, token in variants.items():
            with self.subTest(rule=rule), self.assertRaises(ValueError) as failure:
                products.check_content(token, "public-assets/example.bin")
            message = str(failure.exception)
            self.assertIn(rule, message)
            self.assertIn("public-assets/example.bin", message)
            self.assertNotIn(token.decode(), message)
            with self.assertRaisesRegex(ValueError, "redacted path"):
                products.check_content(token, token.decode())
        products.check_content(b"example prefix: " + b"github_pat_" + b" (no token)")

    def test_product_inventory_and_apk_fail_closed_with_entry_diagnostics(self):
        token = b"ghp_" + b"A" * 36
        web = self.root / "web-scan"
        web.mkdir()
        (web / "main.js").write_bytes(token)
        with self.assertRaisesRegex(ValueError, "github-token, entry main.js"):
            products.inventory(web)
        apk = self.root / "build.apk"
        with zipfile.ZipFile(apk, "w") as archive:
            archive.writestr("AndroidManifest.xml", b"fixture")
            archive.writestr("classes.dex", b"fixture")
            archive.writestr("assets/blob", token)
        with self.assertRaisesRegex(ValueError, "github-token, entry assets/blob"):
            products.inspect_apk(apk, products.ABIS)

    def test_product_receipts(self):
        env = {}
        for index, name in enumerate(("ANDROID", "WEB", "TELEGRAM"), 1):
            env[name + "_ID"] = str(index)
            env[name + "_PRODUCT"] = checksum(name)
        self.assertEqual(len(list(gate.products(env))), 3)
        for key in env:
            with self.assertRaises(ValueError):
                list(gate.products({**env, key: ""}))

    def test_product_inventory(self):
        for kind, entries in [("web", ["index.html", "main.dart.js", "flutter_bootstrap.js",
                                       "assets/a", "canvaskit/canvaskit.js", "canvaskit/canvaskit.wasm"]),
                              ("telegram", ["bin/eatland-telegram", "bin/eatland-telegram.bat", "lib/a.jar"])]:
            root = self.root / kind
            root.mkdir()
            with self.assertRaises(ValueError):
                products.package(kind, root)
            for name in entries:
                path = root / name
                path.parent.mkdir(exist_ok=True)
                if path.suffix == ".jar":
                    with zipfile.ZipFile(path, "w") as jar:
                        for cls in ("eatland/telegram/MainKt", "eatland/sdk/apis/DefaultApi",
                                    "kotlin/jvm/internal/Intrinsics", "okhttp3/OkHttpClient"):
                            jar.writestr(cls + ".class", "fixture")
                else:
                    path.write_bytes(b"fixture")
            binding = dict(repository="owner/repo", ref="refs/heads/main", branch="main",
                           sha="a"*40, tree="b"*40, run_id="1", run_attempt="1",
                           workflow_ref="owner/repo/.github/workflows/checks.yml@refs/heads/main")
            expected = transfer.provenance(kind, binding)
            with patch.object(products, "context", return_value=expected):
                products.package(kind, root)
            record = json.loads((root / "EatLand.json").read_text())
            self.assertEqual(set(record["files"]), {*entries, "EatLand.txt"})
            products.verify_product(kind, root, expected)
            manifest = root / "EatLand.json"
            good_manifest = manifest.read_text()
            for change in (dict(branch="wrong"), dict(workflow_ref="wrong"), dict(run_attempt="2"),
                           dict(check="unknown"), dict(surprise=True), dict(bytes=float(record["bytes"]))):
                manifest.write_text(json.dumps(dict(record, **change)))
                with self.subTest(kind=kind, change=change), self.assertRaises(ValueError):
                    products.verify_product(kind, root, expected)
            manifest.write_text(good_manifest.replace('"check":', '"check":"duplicate","check":', 1))
            with self.assertRaises(ValueError):
                products.verify_product(kind, root, expected)
            manifest.write_text(good_manifest)
            guide = root / "EatLand.txt"
            original = guide.read_bytes()
            guide.write_text("changed")
            with self.assertRaises(ValueError):
                products.verify_product(kind, root, expected)
            guide.write_bytes(original)

            def resign_files():
                files = products.inventory(root)
                del files["EatLand.json"]
                manifest.write_text(json.dumps(products.product_manifest(expected, record["check"], files)))

            required = root / entries[0]
            contents = required.read_bytes()
            for missing in (True, False):
                if missing:
                    required.unlink()
                else:
                    required.write_bytes(b"")
                resign_files()
                with self.subTest(kind=kind, missing=missing), self.assertRaises(ValueError):
                    products.verify_product(kind, root, expected)
                required.write_bytes(contents)
            if kind == "telegram":
                with zipfile.ZipFile(root / "lib/a.jar", "w") as archive:
                    archive.writestr("eatland/telegram/MainKt.class", b"fixture")
                resign_files()
                with self.assertRaises(ValueError):
                    products.verify_product(kind, root, expected)
            for entry in products.inventory(root).keys() - {"EatLand.json"}:
                (root / entry).unlink()
            manifest.write_text(json.dumps(dict(expected, files={}, bytes=0)))
            with self.assertRaises(ValueError):
                products.verify_product(kind, root, expected)
