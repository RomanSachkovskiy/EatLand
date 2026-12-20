#!/bin/bash
set -euo pipefail
[[ ${GITHUB_ACTIONS:-} == true ]]
tmp=$(mktemp -d "$RUNNER_TEMP/ndk.XXXXXXXX")
trap 'rm -rf -- "$tmp"' EXIT
file="$tmp/android-ndk-r28c-linux.zip"
sha256=dfb20d396df28ca02a8c708314b814a4d961dc9074f9a161932746f815aa552f
time python3 scripts/ci/download.py https://dl.google.com/android/repository/android-ndk-r28c-linux.zip "$file" "$sha256"
test "$(stat -c %s "$file")" = 722261334
printf '%s  %s\n' a7b54a5de87fecd125a17d54f73c446199e72a64 "$file" | sha1sum -c
printf '%s  %s\n' "$sha256" "$file" | sha256sum -c
time unzip -q "$file" -d "$tmp"
grep -Eq '^Pkg.Revision *= *28\.2\.13676358[[:space:]]*$' "$tmp/android-ndk-r28c/source.properties"
mkdir -p "$RUNNER_TEMP/eatland-android-sdk/ndk"
mv -T "$tmp/android-ndk-r28c" "$RUNNER_TEMP/eatland-android-sdk/ndk/28.2.13676358"
