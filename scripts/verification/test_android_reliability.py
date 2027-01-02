import importlib
from hashlib import sha256
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


CI = Path(__file__).resolve().parents[1] / "ci"
sys.path.insert(0, str(CI))
gradle = importlib.import_module("android-gradle")
ui = importlib.import_module("android-ui")
download = importlib.import_module("download")
resolve = importlib.import_module("resolve")

FAILURE = """FAILURE: Build failed with an exception.

* Where:
Settings file '/synthetic/android/settings.gradle.kts' line: 14

* What went wrong:
Error resolving plugin [id: 'dev.flutter.flutter-plugin-loader', version: '1.0.0']
> A problem occurred configuring project ':gradle'.
   > Could not resolve all artifacts for configuration 'classpath'.
      > Could not resolve org.jetbrains.kotlin:kotlin-stdlib:2.2.21.
        Required by:
            buildscript of project ':gradle'
         > Repository Gradle Central Plugin Repository is disabled due to earlier error below:
            > Could not resolve org.jetbrains.kotlin:kotlin-gradle-plugins-bom:2.2.20.
               > Could not get resource 'https://plugins.gradle.org/m2/example.pom'.
                  > Could not GET 'https://repo.maven.apache.org/maven2/example.pom'. Received status code 429 from server: Too Many Requests
> There are 6 more failures with identical causes.

* Try:
> Run with --stacktrace option to get the stack trace.

BUILD FAILED in 23s
"""

TELEGRAM_FAILURE = """FAILURE: Build failed with an exception.

* What went wrong:
A problem occurred configuring root project 'eatland-telegram'.
> Could not resolve all artifacts for configuration 'classpath'.
   > Could not resolve org.jetbrains.kotlin:kotlin-gradle-plugin:2.4.21.
     Required by:
         root project : > org.jetbrains.kotlin.jvm:org.jetbrains.kotlin.jvm.gradle.plugin:2.4.21
      > Repository Gradle Central Plugin Repository is disabled due to earlier error below:
         > Could not resolve org.jetbrains.kotlin:kotlin-gradle-plugins-bom:2.4.21.
            > Could not get resource 'https://plugins.gradle.org/m2/example.pom'.
               > Could not GET 'https://repo.maven.apache.org/maven2/org/jetbrains/kotlin/kotlin-gradle-plugins-bom/2.4.21/kotlin-gradle-plugins-bom-2.4.21.pom'. Received status code 429 from server: Too Many Requests

* Try:
> Run with --stacktrace option to get the stack trace.
"""


class TelegramGradleTests(unittest.TestCase):
    def test_persistent_kotlin_bom_429_retries_once_and_fails(self):
        response = subprocess.CompletedProcess([], 1, TELEGRAM_FAILURE)
        with patch.object(resolve.subprocess, "run", return_value=response) as run, \
                patch.object(resolve.time, "sleep") as pause:
            self.assertEqual(resolve.run_with_retry(["gradlew"]), 1)
            self.assertEqual(run.call_count, 2)
            pause.assert_called_once()
            self.assertTrue(30 <= pause.call_args.args[0] <= 45)

    def test_telegram_does_not_retry_later_tasks_or_mixed_failures(self):
        self.assertTrue(resolve.throttled(TELEGRAM_FAILURE))
        for log in (FAILURE, "> Task :test FAILED\n" + TELEGRAM_FAILURE,
                    TELEGRAM_FAILURE.replace("* Try:", "> Dependency verification failed\n* Try:")):
            with self.subTest(log=log):
                self.assertFalse(resolve.throttled(log))


class AndroidGradleTests(unittest.TestCase):
    def test_observed_pre_task_configuration_failure(self):
        self.assertTrue(gradle.retryable(FAILURE))
        self.assertTrue(gradle.retryable(FAILURE.replace(" GET ", " HEAD ")))

    def test_rejects_task_failures_integrity_tls_and_ambiguous_evidence(self):
        wrong_causes = (
            FAILURE + FAILURE,
            "> Task :app:compileDebugKotlin FAILED\n" + FAILURE,
            FAILURE + "\nDependency verification failed",
            FAILURE + "\nTLS handshake error",
            FAILURE.replace("Too Many Requests", "Checksum mismatch"),
            FAILURE.replace("429", "503"),
            FAILURE.replace("https://repo.maven.apache.org", "https://mirror.example.invalid"),
            FAILURE.replace("configuration 'classpath'", "configuration 'runtimeClasspath'"),
            FAILURE.replace("There are 6 more failures with identical causes.", "Execution failed for task ':app:test'."),
            FAILURE.replace("There are 6 more failures with identical causes.", "Could not read unknown descriptor"),
            FAILURE.split("* Try:")[0],
        )
        for log in wrong_causes:
            with self.subTest(log=log):
                self.assertFalse(gradle.retryable(log))

    def test_retries_at_most_once_and_propagates_recovery_exit(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "gradle.log"
            for first, last, expected, calls in (
                (FAILURE, "", 0, 2),
                (FAILURE, FAILURE, 1, 2),
                ("dependency verification failed\n" + FAILURE, "", 1, 1),
                ("", "", 0, 1),
            ):
                with self.subTest(first=first[:40], last=last[:40]):
                    values = iter([first, last])

                    def run(command, stdout, stderr):
                        log = next(values)
                        stdout.write(log.encode())
                        return subprocess.CompletedProcess(command, bool(log))

                    with patch.object(gradle.subprocess, "run", side_effect=run) as invoke, \
                            patch.object(gradle.time, "sleep") as pause:
                        self.assertEqual(gradle.assemble(["synthetic-gradlew"], path), expected)
                        self.assertEqual(invoke.call_count, calls)
                        self.assertEqual(pause.call_count, calls - 1)

    def test_build_entrypoint_hides_gradle_errors_from_flutter_and_restores_wrapper(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "android").mkdir()
            (root / "tmp").mkdir()
            wrapper = root / "android/gradlew"
            original = """#!/bin/sh
printf '%s\n' "$@" >> "$TRACE"
cat "$FIXTURE" >&2
exit 1
"""
            wrapper.write_text(original)
            wrapper.chmod(0o755)
            flutter = root / "flutter"
            flutter.write_text("""#!/bin/sh
./android/gradlew assembleDebug > "$RUNNER_TEMP/child.log" 2>&1
code=$?
cat "$RUNNER_TEMP/child.log"
if grep -q 'Could not get resource' "$RUNNER_TEMP/child.log"; then exit 99; fi
exit "$code"
""")
            flutter.chmod(0o755)
            (root / "fixture").write_text(FAILURE.replace("429", "503"))
            env = dict(os.environ, PATH=f"{root}:{os.environ['PATH']}",
                       GITHUB_ACTIONS="true", WORKERS="4", PROBE="false", GITHUB_WORKSPACE=str(CI.parents[1]),
                       RUNNER_TEMP=str(root / "tmp"), TRACE=str(root / "calls"), FIXTURE=str(root / "fixture"))
            result = subprocess.run(["bash", CI / "build-android.sh"], cwd=root, env=env,
                                    capture_output=True, text=True, timeout=10)
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            self.assertIn("503", result.stdout, result.stderr)
            self.assertEqual((root / "calls").read_text().splitlines(),
                             ["--dependency-verification", "strict", "--console=plain", "assembleDebug"])
            self.assertEqual(wrapper.read_text(), original)
            self.assertFalse((root / "android/gradlew.eatland-original").exists())


class AndroidUiTests(unittest.TestCase):
    def test_window_focus_requires_both_and_no_lock(self):
        windows = ("mFocusedApp=ActivityRecord{abc u0 eatland.client/.MainActivity}\n"
                   "mCurrentFocus=Window{abc u0 eatland.client/.MainActivity}\n")
        self.assertEqual(ui.focus_state(windows, ui.PACKAGE), "ready")
        self.assertEqual(ui.focus_state(windows + "mShowingLockscreen=true", ui.PACKAGE), "locked")
        for value, outcome in (("foreign/.Private", "foreign-window"),
                               ("com.android.systemui/.Private", "system-ui"),
                               ("com.android.permissioncontroller/.Private", "permission-ui"),
                               ("null", "no-focus")):
            sample = windows.split("mCurrentFocus=")[0] + "mCurrentFocus=" + value
            self.assertEqual(ui.focus_state(sample, ui.PACKAGE), outcome)

    def test_launcher_wait_restarts_on_overlay_and_times_out_closed(self):
        with patch.object(ui, "sample", side_effect=["ready", "ready", "foreign-window",
                                                     "ready", "ready", "ready"]) as probe, \
                patch.object(ui.time, "sleep"):
            ui.wait_ready(None)
            self.assertEqual(probe.call_count, 6)
        with patch.object(ui, "sample", return_value="foreign-window"), \
                patch.object(ui.time, "monotonic", side_effect=[0, 1, 62]), \
                patch.object(ui.time, "sleep"), self.assertRaises(RuntimeError):
            ui.wait_ready(None, home=False)

    def test_launcher_probe_uses_resolved_home_for_user_zero(self):
        def shell(*args):
            return {"getprop": "1", "am": "0", "cmd": "home.example/.Launcher",
                    "dumpsys": "mFocusedApp=home.example/.Launcher\nmCurrentFocus=home.example/.Launcher"}[args[0]]

        self.assertEqual(ui.sample(shell, True), "ready")
        self.assertEqual(ui.sample(shell, False), "foreign-app")

    def test_requires_both_visible_app_labels(self):
        title = '<node package="eatland.client" bounds="[0,0][9,9]" text="EatLand"/>'
        unavailable = '<node package="eatland.client" bounds="[1,1][9,9]" content-desc="Сервер недоступен"/>'
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "hierarchy.xml"
            for fragment, status in (
                (title + unavailable, "pass"),
                (title, "missing-backend-label"),
                (unavailable, "missing-title-label"),
                (title + unavailable.replace("eatland.client", "foreign"), "missing-backend-label"),
                (unavailable.replace("[1,1][9,9]", "[0,0][0,0]"), "no-visible-app-nodes"),
                (title[:-2], "invalid-hierarchy"),
                (" " * ui.MAX_XML, "oversize-hierarchy"),
            ):
                path.write_text("<hierarchy>" + fragment + "</hierarchy>")
                self.assertEqual(ui.hierarchy(path), status)

    def test_uiautomator_errors_with_zero_exit_and_adb_timeouts(self):
        for code, output, category in (
            (0, "ERROR: could not get idle state.", "dump-not-idle"),
            (0, "ERROR: null root node returned by UiTestAutomationBridge.", "dump-null-root"),
            (124, "", "dump-timeout"),
            (137, "", "dump-killed"),
            (1, "error: device offline", "dump-device-unavailable"),
            (1, "synthetic arbitrary message", "dump-command-failed"),
            (0, "", "dump-no-success-receipt"),
            (0, "UI hierchary dumped to: /data/local/tmp/eatland-smoke.xml", "dump-ok"),
        ):
            self.assertEqual(ui.dump_status(code, output), category)

    def test_diagnostics_publish_categories_without_raw_window_or_text(self):
        windows = ("mCurrentFocus=Window{fade u0 foreign.example/.Private}\n"
                   "mFocusedApp=ActivityRecord{fade u0 eatland.client/.MainActivity t2}\n")
        result = ui.diagnostics(["dump-not-idle", "dump-not-idle", "missing-both-labels"], windows, "123", "456", 0)
        self.assertEqual(result["focused_window"], "other")
        self.assertEqual(result["focused_application"], "eatland")
        self.assertEqual(result["process"], "changed")
        self.assertEqual(result["samples"]["dump-not-idle"], 2)
        self.assertNotIn("foreign.example", str(result))
        self.assertNotIn("MainActivity", str(result))
        self.assertEqual(ui.diagnostics([], "mCurrentFocus=null", "123", "", 0)["process"], "absent")
        self.assertEqual(ui.diagnostics([], "", "123", "", 124)["process"], "probe-failed")


class NetworkTests(unittest.TestCase):
    def test_connect_backoff_stays_bounded_and_tls_error_never_retries(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "archive"
            responses = [subprocess.CompletedProcess([], 7, "000 0 0")] * 2
            responses.append(subprocess.CompletedProcess([], 60, "503 0 0"))
            with patch.object(download.subprocess, "run", side_effect=responses) as run, \
                    patch.object(download.time, "sleep") as pause, self.assertRaises(RuntimeError):
                download.download("https://example.invalid/", path)
            self.assertEqual(run.call_count, 3)
            self.assertEqual(run.call_args.args[0][:2], ["curl", "--disable"])
            self.assertEqual([int(call.args[0]) for call in pause.call_args_list], [4, 8])

    def test_interrupted_http2_stream_retries_over_https_http11(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "archive"
            expected = sha256(b"complete archive").hexdigest()

            def curl(command, **_):
                fallback = "--http1.1" in command
                entry = Path(command[command.index("--output") + 1])
                entry.write_bytes(payload if fallback else b"partial")
                return subprocess.CompletedProcess(command, 0 if fallback else 92, "200 12 1")

            for payload in (b"tampered archive", b"complete archive"):
                with patch.object(download.subprocess, "run", side_effect=curl) as run, \
                        patch.object(download.time, "sleep") as pause:
                    if payload == b"complete archive":
                        download.download("https://example.invalid/", path, expected)
                        self.assertEqual(path.read_bytes(), payload)
                    else:
                        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                            download.download("https://example.invalid/", path, expected)
                        self.assertFalse(path.exists())
                first, second = [call.args[0] for call in run.call_args_list]
                self.assertNotIn("--http1.1", first)
                self.assertIn("--http1.1", second)
                self.assertEqual(second.count("=https"), 2)
                self.assertNotIn("--insecure", second)
                pause.assert_called_once()

    def test_http2_failure_without_digest_is_not_retried(self):
        with tempfile.TemporaryDirectory() as directory:
            response = subprocess.CompletedProcess([], 92, "200 12 1")
            with patch.object(download.subprocess, "run", return_value=response) as run, \
                    patch.object(download.time, "sleep") as pause, self.assertRaises(RuntimeError):
                download.download("https://example.invalid/", Path(directory) / "archive")
            run.assert_called_once()
            pause.assert_not_called()
