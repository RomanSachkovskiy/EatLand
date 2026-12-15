#!/bin/sh
set -eu
[ "${GITHUB_ACTIONS:-}" = true ] || { echo 'Run Android setup in GitHub Actions.' >&2; exit 1; }
root="$RUNNER_TEMP/eatland-android-sdk"
temporary=$(mktemp -d "$RUNNER_TEMP/eatland-android.XXXXXXXX")
trap 'rm -rf -- "$temporary"' EXIT
mkdir -p "$root/platforms" "$root/build-tools" "$root/cmdline-tools"
android_hashes="$RUNNER_TEMP/eatland-android-sha256.txt"
: > "$android_hashes"
# Google publishes these Linux ZIP checksums in repository2-1.xml.
install_package() (
  zip=$1 digest=$2 destination=$3
  curl -fsSL --retry 3 --proto '=https' --proto-redir '=https' \
    "https://dl.google.com/android/repository/$zip" -o "$temporary/$zip"
  printf '%s  %s\n' "$digest" "$temporary/$zip" | sha1sum --check
  actual=$(sha256sum "$temporary/$zip")
  actual=${actual%% *}
  if [ "${EATLAND_REQUIRE_ANDROID_SHA256:-}" = true ]; then
    expected=$(printf '%s\n' "${EATLAND_ANDROID_ARCHIVE_SHA256:?Missing reviewed Android digests}" |
      awk -v file="$zip" 'NF == 2 && $2 == file { print $1 }')
    [ "$actual" = "$expected" ] || { printf 'SHA-256 mismatch: %s\n' "$zip" >&2; exit 1; }
  fi
  printf '%s  %s\n' "$actual" "$zip" >> "$android_hashes"
  unzip -q "$temporary/$zip" -d "$temporary/unpacked"
  set -- "$temporary/unpacked/"*
  [ "$#" = 1 ] && [ -f "$1/source.properties" ]
  mv -- "$1" "$destination"
  rmdir "$temporary/unpacked"
)
install_package platform-36_r02.zip 2c1a80dd4d9f7d0e6dd336ec603d9b5c55a6f576 "$root/platforms/android-36"
install_package build-tools_r36_linux.zip b0b6376977657e8ad9b969bacf4093601da2c6fb "$root/build-tools/36.0.0"
install_package commandlinetools-linux-13114758_latest.zip 5fdcc763663eefb86a5b8879697aa6088b041e70 "$root/cmdline-tools/19.0"
hosted_sdk=${ANDROID_HOME:-${ANDROID_SDK_ROOT:?Missing hosted Android SDK}}
cp -R "$hosted_sdk/licenses" "$root/licenses"
# Hosted adb is used for toolchain discovery. It is not part of the debug build.
if [ -d "$hosted_sdk/platform-tools" ]; then
  ln -s "$hosted_sdk/platform-tools" "$root/platform-tools"
fi
printf '%s\n' "$root/cmdline-tools/19.0/bin" >> "$GITHUB_PATH"
printf '%s\n' "ANDROID_HOME=$root" "ANDROID_SDK_ROOT=$root" >> "$GITHUB_ENV"
