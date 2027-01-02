#!/usr/bin/env bash
set -euo pipefail
[[ ${GITHUB_ACTIONS:-} == true ]]
[[ ${EATLAND_SIGNING_BUNDLE_V1+x}${MOON_SIGNING_BUNDLE_V1+x} == '' ]]
evidence="$RUNNER_TEMP/eatland-runtime-evidence"
temporary=$(mktemp -d "$RUNNER_TEMP/android-runtime.XXXXXXXX")
export ANDROID_AVD_HOME="$temporary/avd"
mkdir "$ANDROID_AVD_HOME"
package=eatland.client
serial=emulator-5554
apk="$temporary/input/EatLand-android-universal-debug-${GITHUB_SHA:0:12}.apk"
api_token=${GH_TOKEN:?}
unset GH_TOKEN
adb="$ANDROID_HOME/platform-tools/adb"
emulator="$ANDROID_HOME/emulator/emulator"
pid=
adb_pid=
stage=apk
checks=0
observed_ns=0
mark() {
  printf '%s\tPASS\n' "$1" >> "$evidence/checks.tsv"
  echo "Android $1 passed at $(date -u +%T)"
  checks=$((checks + 1))
}
device() { timeout --kill-after=3 20 "$adb" -s "$serial" "$@"; }
source "$(dirname "${BASH_SOURCE[0]}")/android-teardown.sh"
trap finish EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
trap 'exit 129' HUP
: > "$evidence/checks.tsv"
stage=avd
printf 'no\n' | timeout 30 "$ANDROID_HOME/cmdline-tools/19.0/bin/avdmanager" create avd \
  --name eatland-smoke --package 'system-images;android-36;default;x86_64' --device pixel
source scripts/common/adb.sh
setsid "$emulator" -avd eatland-smoke -port 5554 -accel on -gpu swiftshader \
  -no-window -no-audio -no-snapshot -wipe-data -no-boot-anim > "$temporary/emulator.log" 2>&1 &
pid=$!
stage=boot
deadline=$((SECONDS + 240))
adb_ready=0
while (( SECONDS < deadline )); do
  if ! kill -0 "$pid" 2>/dev/null; then echo 'Emulator exited before Android boot.' >&2; exit 1; fi
  if [[ $(device get-state 2>/dev/null || true) == device ]]; then
    if [[ $adb_ready == 0 ]]; then
      mark emulator-process-and-adb
      adb_ready=1
    fi
    if [[ $(device shell getprop sys.boot_completed | tr -d '\r') == 1 ]]; then break; fi
  fi
  sleep 2
done
if (( SECONDS >= deadline )); then echo 'Android boot timeout.' >&2; exit 124; fi
mark android-boot-complete
echo "Boot completed at second $SECONDS"
device shell svc power stayon true
stage=transfer
mkdir "$temporary/input"
GH_TOKEN="$api_token" python3 scripts/ci/receive_apk.py "$temporary/input"
GH_TOKEN="$api_token" python3 scripts/ci/test-apk.py "$temporary"
unset api_token
cp "$temporary/input/manifest.json" "$evidence/apk-manifest.json"
cp "$temporary/input/apk-transport.json" "$evidence/"
stage=apk
sha256sum "$apk" > "$evidence/apk.sha256"
"$ANDROID_HOME/build-tools/36.0.0/aapt2" dump badging "$apk" > "$temporary/badging.txt"
python3 - "$temporary/badging.txt" "$package" > "$evidence/apk-identity.txt" <<'PY'
from pathlib import Path
import re, sys

data = Path(sys.argv[1]).read_text()
package = sys.argv[2]
assert re.search(r"^package: name='" + re.escape(package) + "'", data, re.M)
assert re.search(r"^launchable-activity: name='" + re.escape(package + ".MainActivity") + "'", data, re.M)
permissions = set(re.findall(r"^uses-permission[^:]*: name='([^']+)'", data, re.M))
assert "android.permission.INTERNET" in permissions
assert permissions <= {"android.permission.INTERNET", package + ".DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION"}, sorted(permissions)
print(package, package + ".MainActivity", *sorted(permissions), sep="\n")
PY
mark apk-identity-and-permissions
stage=install
install_code=0
test "$(device shell getprop ro.product.cpu.abi | tr -d '\r')" = x86_64
time device install "$apk" > "$temporary/install.txt" || install_code=$?
printf 'install_exit=%s\n' "$install_code" > "$evidence/install.txt"
[[ $install_code == 0 ]]
grep -Fx Success "$temporary/install.txt" >> "$evidence/install.txt"
device shell pm path "$package" | grep '^package:' >/dev/null
mark apk-installed-with-expected-package
device shell cmd connectivity airplane-mode enable
device shell svc wifi disable
device shell svc data disable
device shell settings get global airplane_mode_on | tr -d '\r' | grep -Fx 1
stage=launch
device shell input keyevent KEYCODE_WAKEUP
device shell wm dismiss-keyguard
stage=launcher-ready
timeout --kill-after=3 90 python3 scripts/ci/android-ui.py ready
stage=launch
device logcat -c
launch_code=0
device shell am start -W -n "$package/.MainActivity" > "$temporary/launch.txt" || launch_code=$?
printf 'launch_exit=%s\n' "$launch_code" > "$evidence/launch.txt"
[[ $launch_code == 0 ]]
grep -E '^(Status: ok|Activity: eatland\.client/)' "$temporary/launch.txt" >> "$evidence/launch.txt"
grep -Fx 'Status: ok' "$temporary/launch.txt" >/dev/null
app_pid=$(device shell pidof -s "$package" | tr -d '\r')
[[ $app_pid =~ ^[0-9]+$ ]]
mark activity-and-app-process
stage=visible-ui
deadline=$((SECONDS + 75))
ui=scripts/ci/android-ui.py
samples="$temporary/ui-samples.txt"
: > "$samples"
while (( SECONDS < deadline )); do
  dump_exit=0
  device shell 'rm -f /data/local/tmp/eatland-smoke.xml && uiautomator dump /data/local/tmp/eatland-smoke.xml' \
    > "$temporary/dump.txt" 2>&1 || dump_exit=$?
  outcome=$(python3 "$ui" dump "$dump_exit" "$temporary/dump.txt")
  if [[ $outcome == dump-ok || $outcome == dump-no-success-receipt ]]; then
    printf '%s\n' "$outcome" >> "$samples"
    if device exec-out cat /data/local/tmp/eatland-smoke.xml > "$temporary/view.xml" 2>/dev/null; then
      outcome=$(python3 "$ui" hierarchy "$temporary/view.xml")
    else
      outcome=hierarchy-read-failed
    fi
    if [[ $outcome == pass ]]; then
      printf 'EatLand\nСервер недоступен\n' > "$evidence/ui.txt"
      break
    fi
  fi
  printf '%s\n' "$outcome" >> "$samples"
  sleep 2
done
if [[ ! -s "$evidence/ui.txt" ]]; then
  pid_exit=0
  current_pid=$(device shell 'pidof -s eatland.client || test $? -eq 1' 2>/dev/null | tr -d '\r') || pid_exit=$?
  device shell dumpsys window > "$temporary/windows.txt" 2>/dev/null || true
  python3 "$ui" diagnostics "$samples" "$temporary/windows.txt" "$app_pid" "$current_pid" "$pid_exit" \
    > "$evidence/ui-diagnostics.json"
  echo 'Expected Flutter UI not visible before timeout. See ui-diagnostics.json.' >&2
  exit 124
fi
mark visible-shell-and-unavailable-backend
stage=encrypted-guest
python3 scripts/ci/storage-ui.py --guest-only
stage=observation
observation_start=$(python3 -c 'import time; print(time.monotonic_ns())')
sleep 15
observation_end=$(python3 -c 'import time; print(time.monotonic_ns())')
observed_ns=$((observation_end - observation_start))
(( observed_ns >= 15000000000 ))
[[ $(device shell pidof -s "$package" | tr -d '\r') == "$app_pid" ]]
device logcat -b events -d -t 2000 -s am_crash am_anr > "$temporary/events.txt"
device logcat -b crash -d -t 1000 > "$temporary/crashes.txt"
python3 - "$temporary/events.txt" "$temporary/crashes.txt" "$package" > "$evidence/logcat-summary.txt" <<'PY'
from pathlib import Path
import sys
events, crashes = (Path(path).read_text(errors="replace") for path in sys.argv[1:3])
package = sys.argv[3]
unexpected = 0
for tag, contents in (("am_crash", events), ("am_anr", events), ("crash_buffer", crashes)):
    count = sum(package in line and (tag == "crash_buffer" or tag in line)
                for line in contents.splitlines())
    print(f"{tag}: {count} matching lines")
    unexpected += count
sys.exit(bool(unexpected))
PY
mark process-stable-no-crash-or-anr
stage=storage
device install "$temporary/test.apk" | grep -Fx Success
timeout 180 "$adb" -s "$serial" shell am instrument -w eatland.client.test/eatland.client.StorageChecks |
  tr -d '\r' > "$temporary/storage"
grep -Fx 'INSTRUMENTATION_RESULT: result=PASS' "$temporary/storage"
grep -Fx 'INSTRUMENTATION_CODE: -1' "$temporary/storage"
python3 scripts/ci/storage-ui.py --existing
printf 'PASS\n' > "$evidence/o12.txt"
stage=complete
