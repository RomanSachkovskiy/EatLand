# Development

All tool installation, SDK generation, heavy tests, builds and dependency audits
run on standard GitHub-hosted Ubuntu 24.04 runners. The signing task runs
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
Inspect the audit artifact for queried coordinates, response counts, time,
advisory IDs and incomplete responses. Check its `SHA256SUMS` and confirm
the attached provenance matches the run. Advisory results describe the
queried versions at the recorded audit time.

## Android runtime smoke

GitHub documents Android SDK hardware acceleration on standard hosted Linux
runners. The hosted check verifies `/dev/kvm` access and runs
`emulator -accel-check` before starting an AVD. [Runner support](https://docs.github.com/en/actions/reference/runners/github-hosted-runners) · [Android emulator acceleration](https://developer.android.com/studio/run/emulator-acceleration)

After publication and approval, dispatch **EatLand Android runtime smoke**
on `main` with `expected_sha` equal to the full SHA checked by strict CI.
The workflow uses standard `ubuntu-24.04` runners and a 30-minute job limit.
It downloads Google Emulator 37.3.10, platform-tools 37.0.3 and AOSP API 36
`default;x86_64` revision 2. Google supplies SHA-1 for these three archives
in its metadata. The job checks each published checksum before extraction
and reports the observed SHA-256. The Flutter and Android build inputs
retain their reviewed SHA-256 pins. [SDK metadata](https://dl.google.com/android/repository/repository2-1.xml) · [System-image metadata](https://dl.google.com/android/repository/sys-img/android/sys-img2-1.xml)

The scenario builds a debug APK with an empty backend origin, then checks
boot, installation, package and activity, visible Flutter UI and unavailable
backend text through the Android UI hierarchy. It observes the app for 15
seconds and checks for crash and ANR. The arch, runner image, tools, KVM
result, APK hash, assertion results, bounded logcat counts and cleanup
outcome are recorded in the seven-day evidence artifact. Verify its
`SHA256SUMS` and exact SHA/TREE. The job uses synthetic local inputs and
uploads neither the APK nor raw logs. A missing usable KVM capability
records `BLOCKED` and leaves the job unsuccessful. A debug build and an
emulator run are separate results.

## Release path

The first production release for each component is gated by the
[release storage adapter review](RELEASE_RETENTION.md) and the
[notice requirements for its exact payload](THIRD_PARTY_NOTICES.md).
