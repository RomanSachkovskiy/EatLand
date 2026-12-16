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
apk="$temporary/input/app-debug.apk"
api_token=${GH_TOKEN:?}
unset GH_TOKEN
adb="$ANDROID_HOME/platform-tools/adb"
emulator="$ANDROID_HOME/emulator/emulator"
pid=
stage=apk
checks=0
mark() {
  printf '%s\tPASS\n' "$1" >> "$evidence/checks.tsv"
  echo "Android $1 passed at $(date -u +%T)"
  checks=$((checks + 1))
}
device() { timeout --kill-after=3 20 "$adb" -s "$serial" "$@"; }
finish() {
  local code=$?
  trap - EXIT
  if [[ -n $pid ]]; then
    device emu kill >/dev/null 2>&1 || true
    for _ in {1..10}; do
      kill -0 "$pid" 2>/dev/null || break
      sleep 1
    done
    if kill -0 "$pid" 2>/dev/null; then
      kill "$pid" 2>/dev/null || true
      sleep 2
      kill -KILL "$pid" 2>/dev/null || true
    fi
    wait "$pid" 2>/dev/null || true
    if kill -0 "$pid" 2>/dev/null; then code=1; stage=cleanup; fi
  fi
  timeout --kill-after=2 10 "$adb" kill-server >/dev/null 2>&1 || true
  if ! rm -rf -- "$temporary"; then code=1; stage=cleanup; fi
  if [[ $code == 0 ]]; then
    mark cleanup
    printf 'PASS\n' > "$evidence/result.txt"
  else
    printf 'FAIL\n' > "$evidence/result.txt"
  fi
  printf 'stage=%s\nexit=%s\nscenarios=1\nchecks_passed=%s\nboot_timeout_seconds=240\nui_timeout_seconds=75\nobservation_seconds=15\n' \
    "$stage" "$code" "$checks" > "$evidence/execution.txt"
  exit "$code"
}
trap finish EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
: > "$evidence/checks.tsv"
stage=avd
printf 'no\n' | timeout 30 "$ANDROID_HOME/cmdline-tools/19.0/bin/avdmanager" create avd \
  --name eatland-smoke --package 'system-images;android-36;default;x86_64' --device pixel
timeout 15 "$adb" start-server
"$emulator" -avd eatland-smoke -port 5554 -accel on -gpu swiftshader \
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
device shell svc power stayon true
stage=transfer
mkdir "$temporary/input"
GH_TOKEN="$api_token" python3 scripts/ci/receive_apk.py "$temporary/input"
unset api_token
cp "$temporary/input/manifest.json" "$evidence/apk-manifest.json"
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
device install "$apk" > "$temporary/install.txt" || install_code=$?
printf 'install_exit=%s\n' "$install_code" > "$evidence/install.txt"
[[ $install_code == 0 ]]
grep -Fx Success "$temporary/install.txt" >> "$evidence/install.txt"
device shell pm path "$package" | grep '^package:' >/dev/null
mark apk-installed-with-expected-package
stage=launch
device shell input keyevent KEYCODE_WAKEUP
device shell input keyevent 82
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
while (( SECONDS < deadline )); do
  if device shell uiautomator dump /data/local/tmp/eatland-smoke.xml >/dev/null 2>&1 &&
     device exec-out cat /data/local/tmp/eatland-smoke.xml > "$temporary/view.xml" &&
     python3 - "$temporary/view.xml" "$package" > "$temporary/ui.txt" <<'PY'
from pathlib import Path
from xml.etree import ElementTree
import sys
try:
    tree = ElementTree.fromstring(Path(sys.argv[1]).read_bytes())
except ElementTree.ParseError:
    sys.exit(1)
labels = {
    label.strip() for node in tree.iter("node")
    if node.get("package") == sys.argv[2] and node.get("bounds") not in (None, "[0,0][0,0]")
    for attr in ("text", "content-desc")
    for label in node.get(attr, "").splitlines()
}
expected = ("EatLand", "Backend unavailable")
if not set(expected) <= labels:
    sys.exit(1)
print(*expected, sep="\n")
PY
  then
    cp "$temporary/ui.txt" "$evidence/ui.txt"
    break
  fi
  sleep 2
done
if [[ ! -s "$evidence/ui.txt" ]]; then echo 'Expected Flutter UI not visible before timeout.' >&2; exit 124; fi
mark visible-shell-and-unavailable-backend
stage=observation
sleep 15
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
stage=complete
