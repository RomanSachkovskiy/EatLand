"""Regression cases for the same EXIT handler used by Android smoke."""
from pathlib import Path
import subprocess
import tempfile
import unittest

TEARDOWN = Path(__file__).resolve().parents[1] / "ci/android-teardown.sh"


class AndroidTeardownTests(unittest.TestCase):
    def teardown_probe(self, shell):
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            result = subprocess.run(
                ["bash", "-euo", "pipefail", "-c", r'''
source "$1"
temporary="$2/avd"
evidence="$2/evidence"
mkdir "$temporary" "$evidence"
checks=7
observed_ns=15000000001
stage=complete
pid=
adb_pid=
adb_port=42424
adb=adb-fixture
mark() {
    printf '%s\tPASS\n' "$1" >> "$evidence/checks.tsv"
    checks=$((checks + 1))
}
''' + shell + r'''
trap finish EXIT
''', "teardown-test", str(TEARDOWN), work],
                timeout=12, capture_output=True, text=True,
            )
            logs = {path.name: path.read_text() for path in (folder / "evidence").iterdir()}
            self.assertFalse((folder / "avd").exists())
            return result, logs

    def test_adb_uses_supported_loopback_socket_and_reports_safe_failure(self):
        result, logs = self.teardown_probe(r"""
configure_adb_socket
[[ $ADB_SERVER_SOCKET == tcp:localhost:42424 ]]
[[ $ANDROID_ADB_SERVER_PORT == 42424 ]]
printf '%s\n' 'listening on specified hostname currently unsupported' \
  'raw log should not enter evidence' > "$temporary/adb.log"
record_adb_start_failure process-exited
""")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(logs["adb-start.txt"], "adb_start_failure=unsupported-listen-host\n")
        self.assertNotIn("raw log", result.stderr)
        self.assertNotIn("adb.log", logs)

    def test_adb_failure_timeout_and_inconclusive_probe_fail_closed(self):
        for command_exit in (99, 124):
            with self.subTest(command_exit=command_exit):
                result, logs = self.teardown_probe(f'''
adb_pid=123456
adb_listener() {{ echo "LISTEN users:((adb,pid=$adb_pid,fd=9))"; }}
timeout() {{ printf 'attempt\\n' >> "$evidence/attempts"; return {command_exit}; }}
stop_owned() {{ :; }}
sleep() {{ :; }}
''')
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(logs["attempts"], "attempt\nattempt\n")
                self.assertEqual(logs["result.txt"], "FAIL\n")
                self.assertIn("checks_passed=7\n", logs["execution.txt"])
                self.assertNotIn("checks.tsv", logs)

        result, logs = self.teardown_probe('''
adb_pid=123456
adb_listener() { return 2; }
stop_owned() { :; }
''')
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(logs["result.txt"], "FAIL\n")

    def test_emulator_that_remains_never_gets_cleanup_pass(self):
        result, logs = self.teardown_probe('''
pid=123456
owned_running() { return 0; }
sleep() { :; }
kill() { printf '%s\n' "$*" >> "$evidence/signals"; }
''')
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(logs["signals"], "-s TERM -- -123456\n-s KILL -- -123456\n")
        self.assertEqual(logs["result.txt"], "FAIL\n")
        self.assertNotIn("checks.tsv", logs)

    def test_foreign_listener_is_not_contacted(self):
        result, logs = self.teardown_probe('''
adb_pid=123456
adb_listener() { echo "LISTEN users:((adb,pid=77777,fd=9))"; }
timeout() { touch "$evidence/foreign"; }
stop_owned() { :; }
''')
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("foreign", logs)

    def test_success_and_retry_cleanup_are_idempotent(self):
        result, logs = self.teardown_probe('''
adb_pid=123456
adb_listener() {
    if [[ ! -f "$temporary/adb-stopped" ]]; then echo "LISTEN users:((adb,pid=$adb_pid,fd=9))"; fi
}
timeout() {
    if [[ ! -f "$temporary/first" ]]; then
        touch "$temporary/first"
        return 124
    fi
    touch "$temporary/adb-stopped"
}
stop_owned() { :; }
sleep() { :; }
stop_adb
stop_adb
''')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(logs["checks.tsv"], "cleanup\tPASS\n")
        self.assertEqual(logs["result.txt"], "PASS\n")
        self.assertIn("checks_passed=8\n", logs["execution.txt"])

    def test_stops_real_owned_session_idempotently(self):
        result, logs = self.teardown_probe('''
setsid bash -c 'touch "$1"; sleep 30 & wait' test "$temporary/ready" &
pid=$!
for _ in {1..100}; do
    [[ -f $temporary/ready ]] && break
    sleep .01
done
[[ -f $temporary/ready ]]
stop_owned "$pid"
stop_owned "$pid"
''')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(logs["checks.tsv"], "cleanup\tPASS\n")
