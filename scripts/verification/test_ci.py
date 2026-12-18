"""Small synthetic tests of the exact checks used by hosted CI."""
import hashlib
import io
import json
import os
from pathlib import Path
import runpy
import sys
import tempfile
import unittest
from unittest.mock import patch
import urllib.error
import zipfile

CI = Path(__file__).resolve().parents[1] / "ci"
sys.path.insert(0, str(CI))
import cache_inputs
import gate
import receive_apk
import transfer

audit = runpy.run_path(str(CI / "audit-dependencies.py"))


class IntegrityTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        self.record = dict(sha="a" * 40, tree="b" * 40, producer="android",
                           repository="example/client", run_id="7", run_attempt="1")

    def seal(self, kind):
        data = transfer.manifest(self.folder, kind, self.record)
        (self.folder / "manifest.json").write_bytes(data)
        return hashlib.sha256(data).hexdigest()

    def test_artifact_origin(self):
        apk = self.folder / transfer.apk_name(self.record)
        apk.write_bytes(b"fixture")
        expected = self.seal("apk")
        transfer.verify(self.folder, "apk", self.record, expected)
        for field in self.record:
            with self.subTest(field=field), self.assertRaises(ValueError):
                transfer.verify(self.folder, "apk", {**self.record, field: "other"}, expected)
        apk.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            transfer.verify(self.folder, "apk", self.record, expected)
        apk.unlink()
        with self.assertRaises(ValueError):
            transfer.verify(self.folder, "apk", self.record, expected)

    def test_receive_apk(self):
        apk = self.folder / transfer.apk_name(self.record)
        apk.write_bytes(b"fixture")
        expected = self.seal("apk")
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, "w") as archive:
            for file in self.folder.iterdir():
                archive.write(file, file.name)
        item = dict(name="eatland-android-7-1", id=11, expired=False,
                    digest="sha256:" + hashlib.sha256(stream.getvalue()).hexdigest())

        def download(command, stdout, **kwargs):
            stdout.write(stream.getvalue())

        for mode in ("valid", "corrupt", "cancelled"):
            folder = self.folder / mode
            folder.mkdir()
            listing = {"artifacts": [item]}
            response = dict(head_sha=self.record["sha"], id=7, run_attempt=1)
            jobs = {"jobs": [dict(name="android", conclusion=None,
                                  steps=[dict(name="Upload current debug APK", conclusion="success")])]}
            if mode == "corrupt":
                listing = {"artifacts": [{**item, "digest": "wrong"}]}
            if mode == "cancelled":
                listing = {"artifacts": []}
                jobs = {"jobs": [dict(name="android", conclusion="cancelled")]}
            output = self.folder / "outputs"
            with patch.object(receive_apk, "api", side_effect=[listing, jobs, response]), \
                    patch("subprocess.run", side_effect=download), \
                    patch.dict(os.environ, GITHUB_OUTPUT=str(output)):
                if mode == "valid":
                    receive_apk.receive(folder, self.record)
                    self.assertEqual(output.read_text().strip(), "received=" + expected)
                else:
                    with self.assertRaises((ValueError, RuntimeError)):
                        receive_apk.receive(folder, self.record)

    def test_modified_sdk_and_graph(self):
        for kind, names in (("sdk", ["packages/sdk-dart/pubspec.yaml", "packages/sdk-kotlin/a.kt"]),
                            ("pub", transfer.FILES["pub"])):
            with tempfile.TemporaryDirectory() as tmp:
                self.folder = Path(tmp)
                for name in names:
                    path = self.folder / name
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(b"fixture")
                expected = self.seal(kind)
                path.write_bytes(b"tamper")
                self.seal(kind)
                with self.assertRaises(ValueError):
                    transfer.verify(self.folder, kind, self.record, expected)

    def test_corrupt_or_substituted_cache(self):
        source = self.folder / "cache"
        target = self.folder / "restored"
        source.write_bytes(b"fixture")
        expected = transfer.digest(source)
        self.assertFalse(cache_inputs.copy_checked(source, target, "0" * 64))
        self.assertFalse(target.exists())
        self.assertTrue(cache_inputs.copy_checked(source, target, expected))
        source.write_bytes(b"forged")
        self.assertFalse(cache_inputs.copy_checked(source, target, expected))
        source.unlink()
        source.symlink_to(target)
        self.assertFalse(cache_inputs.copy_checked(source, target, expected))

    def test_scope_and_invalidation(self):
        inputs = [b"lockfile", b"verification-metadata", b"build.gradle.kts"]
        def scope(material, arch="Linux-X64"):
            return cache_inputs.key("android", arch, hashlib.sha256(b"".join(material)).hexdigest())
        key = scope(inputs)
        fingerprint = hashlib.sha256(b"".join(inputs)).hexdigest()
        self.assertTrue(cache_inputs.exact_scope("android", fingerprint, key, key))
        for stale in (scope(inputs, "Linux-ARM64"), key.replace("v1-", "v0-"), None):
            self.assertFalse(cache_inputs.exact_scope("android", fingerprint, key, stale))
        for index in range(len(inputs)):
            changed = inputs.copy()
            changed[index] += b"changed"
            self.assertFalse(cache_inputs.exact_scope("android", fingerprint, key, scope(changed)))
        self.assertNotEqual(key, key.replace("v1-", "v0-"))

    def test_bundle_rejected(self):
        for name in ("EATLAND_SIGNING_BUNDLE_V1", "MOON_SIGNING_BUNDLE_V1"):
            with patch.dict(os.environ, {name: "fixture"}), self.assertRaises(ValueError):
                cache_inputs.guard()

    def test_gate(self):
        jobs = {name: dict(result="success", outputs={}) for name in gate.JOBS}
        jobs["android"]["outputs"]["apk"] = "fixture"
        jobs["runtime"]["outputs"]["received"] = "fixture"
        gate.validate(jobs)
        for name in gate.JOBS:
            for result in ("skipped", "cancelled", "failure", "in_progress"):
                with self.assertRaises(ValueError):
                    gate.validate({**jobs, name: dict(result=result)})
            with self.assertRaises(ValueError):
                gate.validate({k: v for k, v in jobs.items() if k != name})
        jobs["runtime"]["outputs"]["received"] = "other"
        with self.assertRaises(ValueError):
            gate.validate(jobs)

    def test_osv_fail_closed(self):
        for results in ([], [{"next_page_token": "more"}], [{"invalid": True}], None):
            data = io.BytesIO(json.dumps({"results": results}).encode())
            data.url = audit["OSV_URL"]
            error = urllib.error.URLError("fixture") if results is None else None
            with patch("urllib.request.urlopen", return_value=data, side_effect=error), \
                    self.assertRaises((ValueError, urllib.error.URLError)):
                audit["audit"]([("Pub", "fixture", "1")], {"batches_requested": 0})
