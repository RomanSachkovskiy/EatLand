#!/usr/bin/env bash
set -euo pipefail
[[ ${EATLAND_SIGNING_BUNDLE_V1+x}${MOON_SIGNING_BUNDLE_V1+x} == '' ]]
export ANDROID_AVD_HOME
ANDROID_AVD_HOME=$(mktemp -d "$RUNNER_TEMP/storage-avd.XXXXXXXX")
adb="$ANDROID_HOME/platform-tools/adb"
device() { timeout 90 "$adb" -s emulator-5554 "$@"; }
apk=apps/eatland/build/app/outputs/apk/debug/app-debug.apk
tests=apps/eatland/build/app/outputs/apk/androidTest/debug/app-debug-androidTest.apk
test -s "$apk" && test -s "$tests"
sha256sum "$apk" "$tests"
python3 scripts/ci/products.py apk "$apk" --require-compressed
test "$(stat -c %s "$apk")" -le 90000000
for abi in arm64-v8a armeabi-v7a x86_64; do
  unzip -p "$apk" "lib/$abi/libsqlcipher.so" > "$ANDROID_AVD_HOME/$abi.so"
  LC_ALL=C readelf -lW "$ANDROID_AVD_HOME/$abi.so" | awk '/^  LOAD / {print; n++; if ($NF !~ /^0x([48]000|[1-9a-f][0-9a-f]{4,})$/) exit 1} END {if (!n) exit 1}'
done
printf 'no\n' | timeout 30 "$ANDROID_HOME/cmdline-tools/19.0/bin/avdmanager" create avd \
  --name storage --package 'system-images;android-36;default;x86_64' --device pixel
temporary=$ANDROID_AVD_HOME
evidence="$RUNNER_TEMP/storage-evidence"
mkdir -m 700 "$evidence"
pid=
adb_pid=
source scripts/ci/android-teardown.sh
cleanup_storage() {
  local code=$?
  trap - EXIT
  stop_owned "$pid" || code=1
  stop_adb || code=1
  exit "$code"
}
trap cleanup_storage EXIT
trap 'exit 143' TERM HUP INT
source scripts/common/adb.sh
[[ -z $(ss -Hltn 'sport = :5554 or sport = :5555') ]]
started=$SECONDS
setsid "$ANDROID_HOME/emulator/emulator" -avd storage -port 5554 -accel on -gpu swiftshader \
  -no-window -no-audio -no-snapshot -wipe-data -no-boot-anim > "$RUNNER_TEMP/storage-boot.log" 2>&1 &
pid=$!
device wait-for-device
deadline=$((SECONDS + 240))
until [[ $(device shell getprop sys.boot_completed | tr -d '\r') == 1 ]]; do
  (( SECONDS < deadline ))
  sleep 2
done
kill -0 "$pid"
device emu avd name | tr -d '\r' | grep -Fx storage
echo "$((SECONDS - started))" > "$RUNNER_TEMP/boot-seconds"
device shell svc power stayon true
device shell cmd connectivity airplane-mode enable
device shell svc wifi disable
device shell svc data disable
device shell settings get global airplane_mode_on | tr -d '\r' | grep -Fx 1
device install "$apk"
device install "$tests"
device shell am instrument -w eatland.client.test/eatland.client.StorageChecks | tr -d '\r' | tee "$RUNNER_TEMP/storage-result"
grep -Fx 'INSTRUMENTATION_RESULT: result=PASS' "$RUNNER_TEMP/storage-result"
grep -Fx 'INSTRUMENTATION_CODE: -1' "$RUNNER_TEMP/storage-result"
python3 scripts/ci/storage-ui.py
