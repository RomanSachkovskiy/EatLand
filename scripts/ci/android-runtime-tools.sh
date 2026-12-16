#!/usr/bin/env bash
set -euo pipefail
[[ ${GITHUB_ACTIONS:-} == true ]]
[[ ${EATLAND_SIGNING_BUNDLE_V1+x}${MOON_SIGNING_BUNDLE_V1+x} == '' ]]
evidence="$RUNNER_TEMP/eatland-runtime-evidence"

case "${1:-}" in
  preflight)
    mkdir -m 700 "$evidence"
    printf 'FAIL\n' > "$evidence/result.txt"
    printf 'sha=%s\ntree=%s\nrun=%s\nattempt=%s\nevent=%s\nrunner=%s\nimage_os=%s\nimage_version=%s\narch=%s\n' \
      "$GITHUB_SHA" "$(git rev-parse HEAD^{tree})" "$GITHUB_RUN_ID" "$GITHUB_RUN_ATTEMPT" \
      "$GITHUB_EVENT_NAME" "$RUNNER_OS" "${ImageOS:-unknown}" "${ImageVersion:-unknown}" "$(uname -m)" > "$evidence/provenance.txt"
    if [[ $(uname -m) != x86_64 || ! -c /dev/kvm ]]; then
      printf 'BLOCKED\n' > "$evidence/result.txt"
      echo 'Missing x86_64 host or KVM device.' | tee "$evidence/kvm.txt"
      exit 1
    fi
    if [[ ! -r /dev/kvm || ! -w /dev/kvm ]]; then
      sudo setfacl -m "u:$(id -un):rw" /dev/kvm || true
    fi
    if [[ ! -r /dev/kvm || ! -w /dev/kvm ]]; then
      printf 'BLOCKED\n' > "$evidence/result.txt"
      echo 'Hosted runner user lacks read/write access to KVM.' | tee "$evidence/kvm.txt"
      exit 1
    fi
    echo 'KVM character device accessible to runner user.' > "$evidence/kvm.txt"
    ;;
  install)
    # QEMU loads libpulse even when the emulator runs with audio disabled.
    sudo apt-get -o Acquire::Retries=3 update
    sudo apt-get -o Acquire::Retries=3 install -y --no-install-recommends libpulse0
    dpkg-query -W -f='${Package} ${Version}\n' libpulse0 > "$evidence/runner-packages.txt"
    temporary=$(mktemp -d "$RUNNER_TEMP/android-runtime-tools.XXXXXXXX")
    trap 'rm -rf -- "$temporary"' EXIT
    root=${ANDROID_HOME:?}
    install_archive() (
      path=$1 expected=$2 extracted=$3 destination=$4 sha256=$5
      filename=${path##*/}
      archive="$temporary/$filename"
      curl -fsSL --max-time 240 --retry 2 --proto '=https' --proto-redir '=https' \
        "https://dl.google.com/android/repository/$path" -o "$archive"
      printf '%s  %s\n' "$expected" "$archive" | sha1sum --check
      printf '%s  %s\n' "$sha256" "$archive" | sha256sum --check
      actual=$(sha256sum "$archive")
      printf '%s  %s\n' "${actual%% *}" "$filename" >> "$evidence/tool-archives.sha256"
      unzip -q "$archive" -d "$temporary/unpacked"
      test -f "$temporary/unpacked/$extracted/source.properties"
      test ! -e "$destination"
      mkdir -p "$(dirname "$destination")"
      mv "$temporary/unpacked/$extracted" "$destination"
      rm -rf -- "$temporary/unpacked"
    )
    # Stable Linux archives and SHA-1 checksums published by Google SDK metadata.
    if [[ -L "$root/platform-tools" ]]; then unlink "$root/platform-tools"; fi
    install_archive platform-tools_r37.0.3-linux.zip e1579b288a7ae4e9bc28dedec6a154d78b3c04ed platform-tools "$root/platform-tools" 214548146cadb2ca3508143d8a1d4be4c59de5bb837253e3ede89ed74cf450d1
    install_archive emulator-linux_x64-16970787.zip 5f7314368fc6c05c937f6991bb4106214dc389e7 emulator "$root/emulator" a4405349d8a9c52136ab7861e5331dc40e85574bd91cb8889a298a2ff4c52e26
    # The verified ZIP contains the binaries. AVD Manager also needs the local SDK package record.
    if [[ ! -f "$root/emulator/package.xml" ]]; then
      cat > "$root/emulator/package.xml" <<'XML'
<?xml version="1.0" encoding="UTF-8"?>
<generic:repository xmlns:generic="http://schemas.android.com/repository/android/generic/01"
                    xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
  <localPackage path="emulator" obsolete="false">
    <type-details xsi:type="generic:genericDetailsType"/>
    <revision><major>37</major><minor>3</minor><micro>10</micro></revision>
    <display-name>Android Emulator</display-name>
  </localPackage>
</generic:repository>
XML
    fi
    install_archive sys-img/android/x86_64-36_r02.zip 829c076e8ff448a336097ae25a355b495ba36e2c x86_64 "$root/system-images/android-36/default/x86_64" e1b9d9fb665001ef27b16e57d8762a2d54aec6bff617e17506edb8676667b9da
    grep -Eq '^Pkg.Revision[[:space:]]*=[[:space:]]*2(\.0(\.0)?)?[[:space:]]*$' "$root/system-images/android-36/default/x86_64/source.properties"
    timeout 30 "$root/cmdline-tools/19.0/bin/sdkmanager" --sdk_root="$root" --list_installed \
      > "$temporary/installed.txt"
    grep -E '^[[:space:]]*emulator[[:space:]]*\|[[:space:]]*37\.3\.10[[:space:]]*\|' \
      "$temporary/installed.txt" > "$evidence/sdk-emulator-package.txt"
    {
      "$root/platform-tools/adb" version | sed -n '1,2p'
      "$root/emulator/emulator" -version | sed -n '1p'
      grep -E '^Pkg.Revision|^AndroidVersion.ApiLevel|^SystemImage.Abi' "$root/system-images/android-36/default/x86_64/source.properties"
    } > "$evidence/versions.txt"
    if ! timeout 15 "$root/emulator/emulator" -accel-check >> "$evidence/kvm.txt" 2>&1 ||
       ! grep -Fxq 0 "$evidence/kvm.txt"; then
      printf 'BLOCKED\n' > "$evidence/result.txt"
      exit 1
    fi
    ;;
  *) exit 2 ;;
esac
