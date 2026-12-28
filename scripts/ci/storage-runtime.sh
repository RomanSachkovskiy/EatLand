#!/usr/bin/env bash
# Synthetic inputs on a disposable GitHub-hosted AVD only.
set -euo pipefail
[[ ${GITHUB_ACTIONS:-} == true && ${GITHUB_EVENT_NAME:-} == workflow_dispatch ]]
[[ ${EATLAND_SIGNING_BUNDLE_V1+x}${MOON_SIGNING_BUNDLE_V1+x} == '' ]]
exec bash scripts/common/storage.sh
