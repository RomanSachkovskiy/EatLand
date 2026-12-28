#!/usr/bin/env bash
# Optional Debian 13 host preparation. Only install missing packages.
set -euo pipefail
[[ -z ${EATLAND_SIGNING_BUNDLE_V1+x}${MOON_SIGNING_BUNDLE_V1+x} ]]
missing=()
packages=(ca-certificates curl git openssh-client python3 unzip zip tar xz-utils binutils
  coreutils procps iproute2 util-linux libpulse0 libnss3 libx11-6 libgbm1 libasound2t64
  libxkbcommon0 libxcomposite1 libxdamage1 libxrandr2 libatk-bridge2.0-0t64)
command -v "${EATLAND_CHROMIUM:-chromium}" >/dev/null || packages+=(chromium)
command -v node >/dev/null || packages+=(nodejs)
command -v npm >/dev/null || packages+=(npm)
for package in "${packages[@]}"; do
  [[ $(dpkg-query -W -f='${db:Status-Status}' "$package" 2>/dev/null) == installed ]] || missing+=("$package")
done
if (( ${#missing[@]} )); then
  printf 'Missing %s\n' "${missing[@]}"
  [[ ${1:-} == --install ]] || exit 3
  sudo -n apt-get update
  sudo -n apt-get install -y --no-install-recommends "${missing[@]}"
fi
node -e 'if(typeof WebSocket !== "function") process.exit(1)'
python3 -c 'from hashlib import file_digest'
