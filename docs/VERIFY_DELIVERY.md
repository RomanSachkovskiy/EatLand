# Independent delivery verification

Use an isolated Linux x86_64 workstation with a disposable Android emulator,
Chromium, Node.js 24, Python 3, Java 21, `gh`, `jq`, `rg`, `unzip` and an authenticated
GitHub connection with read access to public Actions artifacts. Keep signing
variables out of this environment. This procedure downloads files directly
to its disk, including the Android ZIP larger than 32 MiB. The machine needs
network access to GitHub's artifact download redirect and the official
Flutter and Google Android archives. Alternatively, download the original
ZIPs in GitHub and transfer them intact to this workstation via an approved
file channel. Keep the GitHub metadata and digests from the same attempt.
For a transfer set `EATLAND_DELIVERY_DIR` to the directory containing the four
original files named `ARTIFACT_NAME.zip`. For those archives the procedure
uses the network only for GitHub metadata and logs.

## Download and verify the four archives

Run from a clean checkout of the exact published SHA. Set the successful run
and attempt independently using the Actions result. Use a new work directory
outside the checkout. The sample values identify the audited push attempt.
For later runs, substitute their values while the seven-day archives exist.

```bash
set -euo pipefail
unset EATLAND_SIGNING_BUNDLE_V1 MOON_SIGNING_BUNDLE_V1
run=50373759370
attempt=2
sha=2c8684558629e6ddea5e2ad86b44188f568f5c14
tree=f80dd68c14b8348b3fce27d8c4c8da88ff9cc415
repo=RomanSachkovskiy/EatLand
api="repos/$repo"
checkout=$PWD
work=$(mktemp -d)
test "$(git rev-parse HEAD)" = "$sha"
test "$(git rev-parse HEAD^{tree})" = "$tree"
test -z "$(git status --porcelain)"
test "$(gh api "$api/commits/$sha" --jq .commit.verification.verified)" = true
gh api "$api/actions/runs/$run/attempts/$attempt" > "$work/run.json"
jq -e --arg sha "$sha" --arg attempt "$attempt" '
  .head_sha == $sha and .head_branch == "main" and
  .path == ".github/workflows/checks.yml" and .status == "completed" and
  .conclusion == "success" and (.run_attempt | tostring) == $attempt
' "$work/run.json" >/dev/null
gh api "$api/actions/runs/$run/attempts/$attempt/jobs" > "$work/jobs.json"
jq -e '
  ([.jobs[].name] | sort) == ["android","audit","complete","public-tree","runtime","telegram","web"]
  and all(.jobs[]; .conclusion == "success")
' "$work/jobs.json" >/dev/null
complete=$(jq -er '.jobs[] | select(.name == "complete") | .id' "$work/jobs.json")
gh api "$api/actions/jobs/$complete/logs" > "$work/final-job.log"
graph_seal() {
  rg -o "^.*Z   $1: [0-9a-f]{64}$" "$work/final-job.log" | awk '{print $NF}' | sort -u
}
android_graph=$(graph_seal ANDROID_GRAPH)
telegram_graph=$(graph_seal TELEGRAM_GRAPH)
pub_graph=$(graph_seal PUB_GRAPH)
for seal in "$android_graph" "$telegram_graph" "$pub_graph"; do
  [[ $seal =~ ^[0-9a-f]{64}$ ]]
done
gh api "$api/actions/runs/$run/artifacts?per_page=100" > "$work/artifacts.json"
artifact_args=()
for kind in android web telegram evidence; do
  prefix="eatland-$kind"
  if [[ $kind == evidence ]]; then prefix=ci-evidence; fi
  row=$(jq -er --arg name "$prefix-$run-$attempt" '
    [.artifacts[] | select(.name == $name and (.expired | not))]
    | if length == 1 then .[0] | [.id, (.digest | sub("^sha256:"; ""))] | @tsv else error("artifact unavailable") end
  ' "$work/artifacts.json")
  read -r artifact sha256 <<< "$row"
  [[ $artifact =~ ^[0-9]+$ && $sha256 =~ ^[0-9a-f]{64}$ ]]
  if [[ $kind == android ]]; then android_id=$artifact; fi
  if [[ -n ${EATLAND_DELIVERY_DIR:-} ]]; then
    cp -- "$EATLAND_DELIVERY_DIR/$prefix-$run-$attempt.zip" "$work/$kind.zip"
  else
    gh api "$api/actions/artifacts/$artifact/zip" > "$work/$kind.zip"
  fi
  printf '%s  %s\n' "$sha256" "$work/$kind.zip" | sha256sum --check
  artifact_args+=("--$kind" "$work/$kind.zip" "$sha256")
done
```

In the same shell fetch the pinned verification references. The verifier
uses the ABI JAR hashes in the checked-out Gradle verification metadata.
For the NDK it reproduces the exact official symbol-stripping operation
where necessary. Neither archive is trusted merely because it downloaded.

```bash
python3 scripts/ci/download.py \
  https://storage.googleapis.com/flutter_infra_release/releases/stable/linux/flutter_linux_3.50.3-stable.tar.xz \
  "$work/flutter.tar.xz" 2e33e549e2dc61593bad95296ca55da2bae072c2d84e9c010d80a982037364ce
printf '%s  %s\n' 2e33e549e2dc61593bad95296ca55da2bae072c2d84e9c010d80a982037364ce \
  "$work/flutter.tar.xz" | sha256sum --check

mkdir -p "$work/android-sdk/ndk"
python3 scripts/ci/download.py https://dl.google.com/android/repository/android-ndk-r28c-linux.zip \
  "$work/ndk.zip" dfb20d396df28ca02a8c708314b814a4d961dc9074f9a161932746f815aa552f
printf '%s  %s\n' dfb20d396df28ca02a8c708314b814a4d961dc9074f9a161932746f815aa552f \
  "$work/ndk.zip" | sha256sum --check
unzip -q "$work/ndk.zip" -d "$work/android-sdk/ndk"
mv "$work/android-sdk/ndk/android-ndk-r28c" "$work/android-sdk/ndk/28.2.13676358"

PYTHONPATH=scripts/ci python3 - "$work/gradle" <<'PY'
from pathlib import Path
import sys
from xml.etree import ElementTree

from download import download
from engine_reference import ENGINE, LIBRARIES, METADATA
from transfer import digest

metadata = ElementTree.parse(METADATA).getroot()
modules = Path(sys.argv[1]) / "caches/modules-2/files-2.1/io.flutter"
for component in LIBRARIES.values():
    filename = f"{component}-{ENGINE}.jar"
    query = (f".//{{*}}component[@group='io.flutter'][@name='{component}'][@version='{ENGINE}']"
             f"/{{*}}artifact[@name='{filename}']/{{*}}sha256")
    pins = {item.attrib["value"] for item in metadata.findall(query)}
    if len(pins) != 1:
        raise ValueError(f"Expected one reviewed checksum for {component}")
    folder = modules / component / ENGINE / "independent-download"
    folder.mkdir(parents=True)
    target = folder / filename
    download(f"https://storage.googleapis.com/download.flutter.io/io/flutter/{component}/{ENGINE}/{filename}",
             target, next(iter(pins)))
    if digest(target) not in pins:
        raise ValueError(f"Independent {component} checksum mismatch")
PY

python3 scripts/ci/verify-delivery.py "${artifact_args[@]}" \
  --repository "$repo" --ref refs/heads/main --branch main \
  --workflow-ref "$repo/.github/workflows/checks.yml@refs/heads/main" \
  --sha "$sha" --tree "$tree" --run-id "$run" --run-attempt "$attempt" \
  --event "$(jq -er .event "$work/run.json")" --android-id "$android_id" \
  --android-graph "$android_graph" --telegram-graph "$telegram_graph" --pub-graph "$pub_graph" \
  --flutter-sdk-archive "$work/flutter.tar.xz" --gradle-home "$work/gradle" --android-sdk "$work/android-sdk"
```

## Smoke the verified downloads

Extract the already verified archives into three new directories with
`unzip -q "$work/web.zip" -d "$work/web"` and the equivalent commands for
Telegram and Android. Run Chromium locally at both widths with
`node "$checkout/scripts/web-smoke.mjs" "$work/web"`.
Run `(cd "$work/telegram" && sh bin/eatland-telegram --check)` on Java 21.

Select an isolated API 36 x86_64 emulator with a fresh AVD using
`adb devices`. Use its serial explicitly for every ADB call. From the
verified Android ZIP pick the exact APK named in `manifest.json`. Check the
hash again immediately before installation. With independently pinned
Android Build Tools 36.0.0, run
`zipalign -c -P 16 4 FILE.apk` and `apksigner verify --print-certs FILE.apk`.
Use `aapt2 dump badging FILE.apk` to confirm `eatland.client`,
`eatland.client.MainActivity`, debug mode, INTERNET and the optional
app-scoped receiver permission. Then run `adb -s SERIAL install FILE.apk`.
Launch with
`adb -s SERIAL shell am start -W -n eatland.client/.MainActivity`.
Verify the running PID, visible `EatLand` and `Backend unavailable` in the
UI hierarchy, unchanged PID and no app crash or ANR for at least 15 seconds.
Shut down the disposable emulator. Record the SHA, TREE, run, attempt, ZIP
hashes, APK hash, CPU ABI and results. Hosted evidence still supplies the
full eight-check runtime record. Repeatability on x86_64 does not attest
to runtime on ARM.
