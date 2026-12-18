"""Regression cases for provenance-bound Flutter engine pattern handling."""
from contextlib import redirect_stdout
import hashlib
import io
from pathlib import Path
import tempfile
import tarfile
import unittest
from unittest.mock import patch
import zipfile

from test_acceptance_evidence import elf
import engine_reference
import products


def fingerprint(data):
    return hashlib.sha256(data).hexdigest()


# Synthetic bytes only. These fixtures match the heuristic, not a real token.
MARKER = b"123456789:" + b"A" * 35
WASM = b"\0asm\1\0\0\0" + MARKER


class EngineReferenceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.flutter = self.root / "flutter-sdk"
        self.relative = "canvaskit/canvaskit.wasm"
        source = self.flutter / self.relative
        source.parent.mkdir(parents=True)
        source.write_bytes(WASM)
        self.web = self.root / "web"
        payload = self.web / self.relative
        payload.parent.mkdir(parents=True)
        payload.write_bytes(WASM)
        for name in ("canvaskit/canvaskit.js", "index.html", "main.dart.js",
                     "flutter_bootstrap.js", "assets/fixture"):
            file = self.web / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(b"fixture")

    def test_web_package_and_offline_verifier_accept_only_identical_paths(self):
        matches = engine_reference.web_reference(engine_reference.web_index(self.flutter))
        provenance = {"kind": "web", "sha": "fixture"}
        with redirect_stdout(io.StringIO()), patch.object(products, "context", return_value=provenance):
            products.package("web", self.web, matches)
            products.verify_product("web", self.web, provenance, matches)
        with self.assertRaisesRegex(ValueError, "telegram-bot-token"):
            products.verify_product("web", self.web, provenance)
        for name, data in (
            (self.relative, WASM + b"x"),
            ("assets/fixture", WASM),
            ("canvaskit/../canvaskit/canvaskit.wasm", WASM),
        ):
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "telegram-bot-token"):
                products.check_content(data, name, matches)

    def test_web_archive_reference_requires_pinned_archive(self):
        archive = self.root / "flutter.tar.xz"
        with tarfile.open(archive, "w:xz") as tar:
            tar.add(self.flutter, arcname="flutter/bin/cache/flutter_web_sdk")
        with self.assertRaisesRegex(ValueError, "archive SHA-256"):
            engine_reference.web_archive_index(archive)
        with patch.object(engine_reference, "FLUTTER_ARCHIVE_SHA256", fingerprint(archive.read_bytes())):
            self.assertEqual(engine_reference.web_archive_index(archive), {self.relative: fingerprint(WASM)})

    def android_fixture(self):
        abi = "arm64-v8a"
        name = f"lib/{abi}/libflutter.so"
        component = engine_reference.LIBRARIES[abi]
        version = engine_reference.ENGINE
        filename = f"{component}-{version}.jar"
        path = self.root / "caches/modules-2/files-2.1/io.flutter" / component / version / "fixture" / filename
        path.parent.mkdir(parents=True)
        native = elf(abi) + MARKER
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr(name, native)
        metadata = self.root / "verification.xml"
        metadata.write_text(
            f'<verification-metadata xmlns="https://schema.gradle.org/dependency-verification">'
            f'<components><component group="io.flutter" name="{component}" version="{version}">'
            f'<artifact name="{filename}"><sha256 value="{fingerprint(path.read_bytes())}"/>'
            f'</artifact></component></components></verification-metadata>')
        return name, native, path, metadata

    def test_apk_exact_native_input_passes_and_changed_input_fails(self):
        name, native, jar, metadata = self.android_fixture()
        matches = engine_reference.android_reference(self.root, metadata=metadata)
        path = self.root / "fixture.apk"

        def apk(data):
            with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
                archive.writestr("AndroidManifest.xml", b"fixture")
                archive.writestr("classes.dex", b"fixture")
                archive.writestr(name, data)

        apk(native)
        with redirect_stdout(io.StringIO()):
            self.assertEqual(products.inspect_apk(path, {"arm64-v8a"}, compressed=True, engine=matches),
                             path.stat().st_size)
        apk(native + b"changed")
        with self.assertRaisesRegex(ValueError, "telegram-bot-token"):
            products.inspect_apk(path, {"arm64-v8a"}, compressed=True, engine=matches)
        apk(native)
        jar.write_bytes(jar.read_bytes() + b"not pinned")
        with self.assertRaisesRegex(ValueError, "telegram-bot-token"):
            products.inspect_apk(path, {"arm64-v8a"}, compressed=True, engine=matches)

    def test_reproduced_stripping_only_accepts_exact_output(self):
        name, native, _, metadata = self.android_fixture()
        transformed = native + b"stripped-fixture"

        def strip(command, *, timeout, check):
            self.assertEqual((command[1], command[2], timeout, check), ("--strip-unneeded", "-o", 20, True))
            self.assertEqual(command[-1].read_bytes(), native)
            command[-2].write_bytes(transformed)

        matches = engine_reference.android_reference(self.root, self.root / "sdk", metadata)
        with patch.object(engine_reference.subprocess, "run", side_effect=strip):
            self.assertTrue(matches(name, transformed))
            self.assertFalse(matches(name, transformed + b"tampered"))
            self.assertFalse(matches("lib/arm64-v8a/other.so", transformed))

    def test_other_credential_rules_still_apply_to_trusted_bytes(self):
        for suffix, rule in ((b"ghp_" + b"A" * 36, "github-token"),
                             (b"-----BEGIN " + b"PRIVATE KEY-----", "private-key-header")):
            data = WASM + suffix
            matches = engine_reference.web_reference({self.relative: fingerprint(data)})
            with redirect_stdout(io.StringIO()), self.assertRaisesRegex(ValueError, rule):
                products.check_content(data, self.relative, matches)
