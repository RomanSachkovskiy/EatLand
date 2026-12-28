# Development

Use [developer preflight](DEV_ENVIRONMENT.md) for trusted Linux development
without signing bindings. GitHub-hosted Ubuntu 24.04 runners independently
repeat the required checks. The signing task runs
trusted local checks and the independently reviewed signing helper.

| Tool | Pin |
| --- | --- |
| Flutter / embedded Dart | 3.50.3 / 3.14.3 stable |
| Temurin | 21.0.13.1+2 |
| Kotlin | 2.4.21 |
| Gradle Wrapper, Android / Telegram | 9.3.1 / 8.14.4 |
| AGP | 9.1.1 |
| Android platform | android-36, revision 2 |
| Android Build Tools | 36.0.0 |
| Android command-line tools | 19.0 |
| OpenAPI Generator | 7.28.0 |

Both Gradle Wrapper JARs and ZIPs, Temurin and the generator have
SHA-256 pins. Flutter's pinned source maps to stable Dart 3.14.3. The runner
checks the reviewed SHA-256 against the official Flutter release record and
archive. Android uses Flutter 3.50.3's minimum supported Gradle and AGP pair.
Telegram uses its independent wrapper. Android ZIP names and published checksums come from Google's SDK
repository. Strict CI also verifies the separately reviewed SHA-256 for each
Android ZIP. Hosted adb is used for discovery only.

## Dependency bootstrap and updates

1. For a toolchain or dependency update that needs new locks, open **Actions → EatLand
   dependency bootstrap → Run workflow** on `main` and select `inspect`.
   Confirm the actual run SHA and review the Flutter release record and its
   SHA-256 against the official archive metadata.
2. Run `resolve` on the same signed commit with that SHA-256. It generates both
   SDKs and performs the Android and JVM Gradle resolutions with
   `--write-locks --write-verification-metadata sha256`, and the two Dart pub
   resolutions. It uploads lockfiles, verification metadata, provenance and
   Android ZIP SHA-256 values. The dependency bootstrap has a separate status.
3. Before including files in a signed commit, review the run ID, attempt and
   commit SHA, exact artifact paths, the SHA-256 list and the resolved origins
   and checksums. Run `sha256sum --check SHA256SUMS` at the artifact root.
   Review the hashes recorded by Gradle against trusted upstream artifacts or
   documented upstream checksums. Check the Dart locks use the official pub
   repository and the approved local SDK path. Keep the two separate pub locks.
4. Configure the approved public SSH key as the repository variable
   `EATLAND_SIGNING_PUBKEY` under **Settings → Secrets and variables →
   Actions → Variables** when configuring signature verification. Commit the reviewed public
   Flutter and Android archive SHA-256 values with the strict CI inputs. The
   strict workflow independently checks these pins before unpacking.
5. Present the reviewed lockfiles and verification XML in a separate signed
   commit. On publication, verify the strict workflow against that exact SHA.

## Strict checks

The main workflow fails on missing locks and performs fresh dependency and
tool verification. On a successful run it builds and checks Flutter Android,
Flutter Web and Telegram, reruns the SDK generation for determinism and runs
the adapter tests. The Flutter shell uses the pinned
`material_ui` package for the Material widgets moved out of the Flutter
SDK. Its pub lock records the official archive hashes. The pinned Dart generator template is derived from the verified
CLI JAR and lists the path-encoding helper and three success types used by the
OpenAPI 1.0.0 client. Problem
Details remains a generated model, and the full Dart analyzer runs on the SDK.
The browser smoke uses loopback with two viewports. Android
debug APK and actual runtime launch are separate checks. Treat all Web output as
public. The workflows retain bounded test evidence for seven days.

The [reviewed baseline](evidence/infra-01/FINAL_VERIFICATION.md) records the
actual dependency audit and its limitations. The [third-party notice
inventory](THIRD_PARTY_NOTICES.md) covers the locked client graph. Verify
the exact materials shipped before releasing a binary. Strict CI compares
the exact resolved Pub and Maven coordinate sets with the reviewed inventory.
Inspect the audit folder in ci-evidence for queried coordinates, response counts, time,
advisory IDs and incomplete responses. Check its `SHA256SUMS` and confirm
the attached provenance matches the run. Advisory results describe the
queried versions at the recorded audit time.

## Android runtime smoke

GitHub documents Android SDK hardware acceleration on standard hosted Linux
runners. The hosted check verifies `/dev/kvm` access and runs
`emulator -accel-check` before starting an AVD. [Runner support](https://docs.github.com/en/actions/reference/runners/github-hosted-runners) · [Android emulator acceleration](https://developer.android.com/studio/run/emulator-acceleration)

The combined **EatLand checks** workflow handles pushes, PRs and benchmark
dispatches. Its runtime job boots an isolated device concurrently with APK
compilation. Use the same signed main SHA for each profile. Record run IDs,
attempts and cache state as described in [CI performance](CI_PERFORMANCE.md).
The runtime verifies Google SHA-1 and independently recorded archive SHA-256
for Emulator 37.3.10, platform-tools 37.0.3 and AOSP API 36
`default;x86_64` revision 2 before extraction.
[SDK metadata](https://dl.google.com/android/repository/repository2-1.xml) · [System-image metadata](https://dl.google.com/android/repository/sys-img/android/sys-img2-1.xml)

The scenario consumes the current run’s seven-day debug APK with an empty backend origin, then checks
boot, installation, package and activity, visible Flutter UI and unavailable
backend text through the Android UI hierarchy. It observes the app for 15
seconds and checks for crash and ANR. The arch, runner image, tools, KVM
result, APK hash, assertion results, bounded logcat counts and cleanup
outcome are recorded in the seven-day evidence artifact. Verify its
`SHA256SUMS` and exact SHA/TREE. The job uses synthetic local inputs and
keeps raw logs outside the evidence archive. A missing usable KVM capability
records `BLOCKED` and leaves the job unsuccessful. A debug build and an
emulator run are separate results.

## Release path

The first production release for each component is gated by the
[release storage adapter review](RELEASE_RETENTION.md) and the
[notice requirements for its exact payload](THIRD_PARTY_NOTICES.md).

## Downloading a checked candidate

Use the complete job summary only after the entire run succeeds. Match
the run and attempt suffix on each ZIP and check the API SHA-256 before
extracting into separate empty directories. Products can appear earlier.
Any failed or cancelled run leaves unverified candidates.

- eatland-android contains one universal debug APK and manifest.json.
  Verify its SHA-256 and install with adb install FILE.apk on a compatible
  test device. Each CI attempt generates and removes its own debug signing
  key. Android rejects an in-place update of the same package if the signing
  certificate differs, including when using `adb install -r` with an APK
  from another attempt. Use a fresh test device or emulator. On a disposable
  test device, uninstalling `eatland.client` before reinstalling deletes its
  app data. A stable update path requires a separately approved signing key
  and distribution process.
  The CI option EATLAND_COMPRESS_JNI=true asks AGP to compress native
  libraries. Installation may require additional extracted storage.
- eatland-web contains the static root. Run
  `python3 -m http.server 8000 --bind 127.0.0.1` there and open localhost
  on port 8000. Rebuild with the correct base href for a subdirectory.
  The shell has no configured backend. Repeat the smoke using
  `node scripts/web-smoke.mjs PATH_TO_EXTRACTED_ROOT` on a clean runner.
- eatland-telegram includes bin and lib. With Java 21 run
  `sh bin/eatland-telegram --check` or `bin\\eatland-telegram.bat --check`.
  ZIP extraction can lose executable bits. Only offline validation exists.
- Web and Telegram include EatLand.json with per-file hashes and EatLand.txt.
  The ci-evidence archive has runtime and audit folders. Run
  `sha256sum --check SHA256SUMS` inside each. Keep evidence for seven days.

### Independent download check

Use the [independent verification procedure](VERIFY_DELIVERY.md) on an
authorized Linux workstation when the Android archive exceeds the Cloud
attachment limit. It includes the pinned engine references and smoke steps.

Download the four ZIPs from one successful workflow attempt. Obtain the ZIP
digests from GitHub Actions artifact metadata and the producer graph manifest
digests from the complete job summary. From the tested checkout invoke
`python3 scripts/ci/verify-delivery.py --help` for the exact arguments. Supply all
four ZIP/digest pairs, repository, full ref, branch, workflow ref, SHA, TREE,
run ID, attempt and event from GitHub Actions,
plus the Android artifact ID and the three graph seals. The verifier checks the ZIP bytes, product manifests,
dependency inventory and runtime evidence without running the downloaded files.
Separately run the Web guide on both viewports and the Telegram launcher with
`--check` from the extracted copy. Use an isolated Android device for actual
installation. Record whether the tested device is x86_64 or ARM.

To verify Flutter engine content independently, supply `--flutter-sdk-archive`
with the official Linux Flutter 3.50.3 archive. The verifier checks the archive
SHA-256 and compares the embedded CanvasKit WASM with the delivered file.
Supply `--gradle-home` with the verified Android engine JARs and, when needed,
`--android-sdk` with the independently verified NDK 28.2.13676358. The verifier
uses the pinned Gradle JAR checksums and can reproduce symbol stripping.
The Telegram heuristic remains blocking if an engine reference is missing
or its bytes differ. Other credential rules still apply to verified engines.
