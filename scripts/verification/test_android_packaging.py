"""Regression cases for the Android 16 AAPT2 XML tree format."""
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from test_acceptance_evidence import products

ATTRIBUTE = "http://schemas.android.com/apk/res/android:extractNativeLibs(0x010104ea)"


def manifest(*attributes):
    return "  E: application (line=12)\n" + "".join(f"    A: {a}\n" for a in attributes)


class AndroidPackagingTests(unittest.TestCase):
    def test_aapt2_compiled_true_allows_compressed_jni(self):
        for suffix in ("true", 'true (Raw: "true")'):
            with self.subTest(suffix=suffix):
                products.check_native_extraction(manifest(f"{ATTRIBUTE}={suffix}"), {zipfile.ZIP_DEFLATED})

    def test_false_requires_stored_native_libraries(self):
        layout = manifest(f"{ATTRIBUTE}=false")
        products.check_native_extraction(layout, {zipfile.ZIP_STORED})
        with self.assertRaisesRegex(ValueError, "extractNativeLibs=false"):
            products.check_native_extraction(layout, {zipfile.ZIP_DEFLATED})

    def test_invalid_or_duplicate_compiled_values_fail_closed(self):
        for attrs in (
            (f"{ATTRIBUTE}=true", f"{ATTRIBUTE}=false"),
            (f'{ATTRIBUTE}="true"',),
            (f'{ATTRIBUTE}=false (Raw: "true")',),
            (f"{ATTRIBUTE}=@0x7f000000",),
            (f"{ATTRIBUTE}=true trailing",),
        ):
            with self.subTest(attrs=attrs), self.assertRaises(ValueError):
                products.check_native_extraction(manifest(*attrs), {zipfile.ZIP_DEFLATED})

    def test_custom_attribute_cannot_override_android_boolean(self):
        with self.assertRaisesRegex(ValueError, "extractNativeLibs=false"):
            products.check_native_extraction(
                manifest("urn:custom:extractNativeLibs=true", f"{ATTRIBUTE}=false"), {zipfile.ZIP_DEFLATED})

    def test_requires_the_explicit_build_keystore(self):
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "debug.keystore"
            for setting in ("", str(path), work):
                with patch.dict(products.os.environ, EATLAND_DEBUG_KEYSTORE=setting), \
                        self.assertRaisesRegex(ValueError, "configured for the CI build"):
                    products.debug_keystore()
            path.touch()
            with patch.dict(products.os.environ, EATLAND_DEBUG_KEYSTORE=str(path)):
                self.assertEqual(products.debug_keystore(), path)

    def test_packaging_still_checks_manifest_alignment_and_debug_signature(self):
        badging = (
            "package: name='eatland.client'\n"
            "uses-permission: name='android.permission.INTERNET'\n"
            "launchable-activity: name='eatland.client.MainActivity'\n"
            "application-debuggable\n"
        )
        cert = b"synthetic debug certificate"
        signed = "Signer #1 certificate SHA-256 digest: " + hashlib.sha256(cert).hexdigest()
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            with patch.dict(products.os.environ, JAVA_HOME=work), \
                    patch.object(products.subprocess, "check_output",
                                 side_effect=[badging, manifest(f"{ATTRIBUTE}=true"), signed, cert]) as output, \
                    patch.object(products.subprocess, "run") as align:
                products.android_tools(folder / "app.apk", folder, folder / "debug.keystore",
                                       {zipfile.ZIP_DEFLATED})
        self.assertEqual([Path(call.args[0][0]).name for call in output.call_args_list],
                         ["aapt2", "aapt2", "apksigner", "keytool"])
        self.assertIn(folder / "debug.keystore", output.call_args.args[0])
        self.assertEqual(align.call_args.args[0][1:5], ["-c", "-P", "16", "4"])
        self.assertTrue(align.call_args.kwargs["check"])

    def test_valid_signature_from_another_key_is_rejected(self):
        badging = (
            "package: name='eatland.client'\n"
            "uses-permission: name='android.permission.INTERNET'\n"
            "launchable-activity: name='eatland.client.MainActivity'\n"
            "application-debuggable\n"
        )
        signed = "Signer #1 certificate SHA-256 digest: " + hashlib.sha256(b"another certificate").hexdigest()
        with patch.dict(products.os.environ, JAVA_HOME="/unused"), \
                patch.object(products.subprocess, "check_output",
                             side_effect=[badging, manifest(f"{ATTRIBUTE}=true"), signed, b"expected"]), \
                patch.object(products.subprocess, "run"), \
                self.assertRaisesRegex(ValueError, "current debug build key"):
            products.android_tools(Path("app.apk"), Path("sdk"), Path("debug.keystore"), {zipfile.ZIP_DEFLATED})
