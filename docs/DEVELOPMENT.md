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
public. The workflow retains no runnable binaries.

The [reviewed baseline](evidence/infra-01/FINAL_VERIFICATION.md) records the
actual dependency audit and its limitations. The [third-party notice
inventory](THIRD_PARTY_NOTICES.md) covers the locked client graph. Verify
the exact materials shipped before releasing a binary.

## Android runtime smoke

GitHub documents hardware acceleration for Android SDK tools on standard
Linux hosted runners. The reviewed Ubuntu 24.04 image lists the Android
SDK and platform-tools. The reviewed workflow installed what it needed for
a debug APK. The workflow did not configure or start an emulator or test a
real device. [GitHub-hosted runner support](https://docs.github.com/en/actions/reference/runners/github-hosted-runners)

For an authorized emulator run, use standard `ubuntu-24.04` and check that
the runner exposes accessible `/dev/kvm`. Install reviewed emulator and
x86_64 system-image versions. Boot a temporary AVD with a bounded timeout,
verify acceleration and `sys.boot_completed`, install the debug APK and
launch the activity. Assert the visible shell and its backend-unavailable
state with synthetic data. Report actual boot, install and app outcomes.
An APK alone does not establish runtime success.

## Release path

The first production release for each component is gated by the
[release storage adapter review](RELEASE_RETENTION.md) and the
[notice requirements for its exact payload](THIRD_PARTY_NOTICES.md).
