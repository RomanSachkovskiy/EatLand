"""Synthetic, standard-library checks. Run only on an unsigned test machine."""
import importlib.util
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location(
    "android_release", Path(__file__).resolve().parents[1] / "android/release.py")
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)

PIN = "a" * 64
BADGING = ("package: name='eatland.client' versionCode='3' versionName='0.1.2'\n"
           "launchable-activity: name='eatland.client.MainActivity'\n")
REPORT = ("Verified using v2 scheme (APK Signature Scheme v2): true\n"
          "Signer #1 certificate SHA-256 digest: " + PIN + "\n")


class Updates(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name).resolve()
        (self.root / "outbox").mkdir(mode=0o700)
        for name, value in (("update.p12", "dummy"), ("pin.sha256", PIN + "\n"),
                            ("last-code", "2\n")):
            path = self.root / name
            path.write_text(value)
            path.chmod(0o600)

    def test_bounds_and_malformed_versions(self):
        for value in ("0", "-1", "+3", "02", "3.0", "3\n", "2100000001", "٣"):
            with self.assertRaises(ValueError):
                release.number(value)
        self.assertEqual(release.number("1"), 1)
        self.assertEqual(release.next_code(2), 3)
        self.assertEqual(release.next_code(2099999999), 2100000000)
        for last in (-1, 0, 1, 2100000000, 2100000001):
            with self.assertRaises(ValueError):
                release.next_code(last)

    def test_no_pr_ci_or_git_binding(self):
        for name in ("CI", "GITHUB_ACTIONS", "GITHUB_EVENT_NAME",
                     "EATLAND_SIGNING_BUNDLE_V1", "EATLAND_DEBUG_KEYSTORE"):
            with self.assertRaises(ValueError):
                release.guard({name: ""})

    def test_manifest(self):
        release.identity(BADGING, "E: application", 3)
        for bad in (BADGING.replace("client", "other"), BADGING + BADGING,
                    BADGING + "application-debuggable\n", BADGING.replace("'3'", "'2'"),
                    BADGING.replace("'3'", "'4'"), BADGING + " split='feature'"):
            with self.assertRaises(ValueError):
                release.identity(bad, "E: application", 3)
        for xml in ("", "E: application android:debuggable", "E: application testOnly",
                    "E: application versionCodeMajor", "E: application sharedUserId"):
            with self.assertRaises(ValueError):
                release.identity(BADGING, xml, 3)

    def test_pinned_single_signer(self):
        release.check_report(REPORT, PIN)
        for report in ("", REPORT + REPORT, REPORT.replace(PIN, "b" * 64),
                       REPORT.replace("true", "false"), REPORT + "CN=Android Debug"):
            with self.assertRaises(ValueError):
                release.check_report(report, PIN)

    def test_missing_and_insecure_inputs(self):
        self.assertEqual(release.policy(self.root), (PIN, 3))
        for name in ("last-code", "pin.sha256", "update.p12"):
            path = self.root / name
            path.chmod(0o644)
            with self.assertRaises(ValueError):
                release.policy(self.root)
            path.chmod(0o600)
            saved = self.root / "other"
            path.rename(saved)
            with self.assertRaises(FileNotFoundError):
                release.policy(self.root)
            path.symlink_to(saved)
            with self.assertRaises(ValueError):
                release.policy(self.root)
            path.unlink()
            saved.rename(path)
        (self.root / "pin.sha256").write_text("bad\n")
        with self.assertRaises(ValueError):
            release.policy(self.root)

    def test_counter_and_no_overwrite(self):
        signed = self.root / "fixture"
        signed.write_bytes(b"synthetic")
        target = release.publish(self.root, signed, 3)
        self.assertEqual(target.read_bytes(), b"synthetic")
        self.assertEqual(release.policy(self.root)[1], 4)
        for number in (2, 3, 5):
            with self.assertRaises(ValueError):
                release.publish(self.root, signed, number)
        (self.root / "outbox" / "EatLand-4.apk").write_bytes(b"existing")
        with self.assertRaises(ValueError):
            release.publish(self.root, signed, 4)
        self.assertEqual((self.root / "outbox" / "EatLand-4.apk").read_bytes(), b"existing")

    def test_crash_gap_and_no_reuse(self):
        with patch.object(os, "link", side_effect=OSError):
            with self.assertRaises(OSError):
                release.publish(self.root, self.root / "fixture", 3)
        self.assertEqual(release.policy(self.root)[1], 4)
        self.assertFalse((self.root / "outbox" / "EatLand-3.apk").exists())

    def test_rollback_of_counter_detected_with_outbox(self):
        (self.root / "outbox" / "EatLand-3.apk").write_bytes(b"fixture")
        with self.assertRaises(ValueError):
            release.policy(self.root)

    def test_mismatch_and_signer_failure_stop(self):
        with patch.object(release, "certificate", return_value="b" * 64), \
                patch.object(release, "tool") as command:
            with self.assertRaises(ValueError):
                release.sign("in", "out", "store", b"fixture", PIN, self.root)
            command.assert_not_called()
        with patch.object(release, "certificate", return_value=PIN), \
                patch.object(release, "tool", side_effect=OSError) as command:
            with self.assertRaises(OSError):
                release.sign("in", "out", "store", b"fixture", PIN, self.root)
            self.assertEqual(command.call_count, 1)
            argv, stdin = command.call_args.args
            self.assertNotIn("fixture", " ".join(map(str, argv)))
            self.assertEqual(stdin, b"fixture\nfixture\n")
        self.assertEqual(release.policy(self.root)[1], 3)

    def test_production_date_boundaries(self):
        now = 2_000_000_000
        minimum, reserve = release.MIN_LIFETIME, release.MIN_REMAINING
        release.validate_dates(now, now + minimum, now)
        release.validate_dates(now - minimum, now + reserve, now)
        for start, end in (
            (now - minimum - 1, now - 1),
            (now + 1, now + 1 + minimum),
            (now, now + 2 * release.DAY),
            (now, now + minimum - 1),
            (now - minimum, now + reserve - 1),
        ):
            with self.subTest(start=start, end=end), self.assertRaises(ValueError):
                release.validate_dates(start, end, now)

    def test_invalid_certificate_never_reaches_signer(self):
        store = self.root / "update.p12"
        with patch.object(release, "tool", return_value=(PIN + " 1 2\n").encode()) as cmd:
            with self.assertRaises(ValueError):
                release.sign("in", "out", store, b"fixture", PIN, self.root)
            self.assertEqual(cmd.call_count, 1)
            self.assertEqual(cmd.call_args.args[0][0], "java")

    def test_restore_no_apk_no_counter_and_independent_pin(self):
        before = {p.name: p.read_bytes() for p in self.root.iterdir() if p.is_file()}
        with patch.object(release, "prompt", return_value=b"fixture"), \
                patch.object(release, "certificate", return_value=PIN) as cert, \
                patch.object(release, "policy", side_effect=AssertionError), \
                patch.object(release, "sign", side_effect=AssertionError):
            release.restore_check(self.root, PIN)
            with self.assertRaises(ValueError):
                release.restore_check(self.root, "b" * 64)
            self.assertEqual(cert.call_count, 1)
            cert.return_value = "b" * 64
            with self.assertRaises(ValueError):
                release.restore_check(self.root, PIN)
            cert.side_effect = OSError
            with self.assertRaises(OSError):
                release.restore_check(self.root, PIN)
        self.assertEqual(before, {p.name: p.read_bytes() for p in self.root.iterdir() if p.is_file()})
        self.assertEqual(list((self.root / "outbox").iterdir()), [])
