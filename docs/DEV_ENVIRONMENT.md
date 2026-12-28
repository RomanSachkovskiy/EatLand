# EatLand development and preflight

Use this checkout only for trusted changes. Keep signing and untrusted code
out of the build machine. Removing a variable from a child process does not
remove an existing binding. With a signing binding, the entry point allows
trusted static checks and infrastructure tests and blocks installation,
generation, product builds, instrumentation and audits. Never pass tokens.

## Prepare the existing EatLand configuration

1. Open Settings → Codex Cloud → Environments → EatLand → Edit. Check the
   existing repository RomanSachkovskiy/EatLand, branch main and access.
   Use the existing setup editor. Keep the same environment and integrations.
   Do not snapshot a signing session. In the build setup omit the personal
   signing bundle and any server secrets. Keep signing in its separately
   authorized procedure. Leave vault contents unchanged.
2. Keep restricted networking and the package_managers preset. Add
   `storage.googleapis.com` (Flutter and engine Maven) and `api.osv.dev`
   (fresh OSV). Check access to `dl.google.com`, `pub.dev`,
   `repo.maven.apache.org`, `plugins.gradle.org`, `plugins-artifacts.gradle.org`,
   `services.gradle.org`, `downloads.gradle.org`, `github.com`,
   `release-assets.githubusercontent.com` and the distribution's official
   package repositories. No inbound service or public runner is needed.
3. Apply to this chat in setup. Use the reviewed candidate checkout, or main
   once accepted. The setup command from the repo root is
   `./scripts/dev/setup.sh --system`. Append `--runtime` for KVM hosts only.
   Run again to measure reuse. Review the report before saving. Do not
   publish a failed build or a machine containing temporary keys.
4. Save for future chats in the setup editor and wait for publication.
   An ordinary chat settings update alone cannot preserve installed files.
   Record the published version. Start a separate task in EatLand, check
   the source version and run the following from the matching checkout.

~~~sh
git ls-remote origin HEAD refs/heads/main
git status --short --branch
./scripts/dev/doctor.sh
./scripts/dev/preflight.sh quick
./scripts/dev/preflight.sh full
~~~

Compare the doctor matrix, receipts and elapsed times across fresh tasks.
If the snapshot omitted the cache, run setup in the same environment again.
A successful setup without KVM confirms only the build profile. The doctor
also reports runtime and online availability, so review each row.

## Host and cache

Target Linux x86_64, Debian 13 or compatible, Python 3.11+, Node with global
WebSocket (22+), npm and Chromium. See [host packages](../scripts/dev/system.sh)
for the full list. The optional `--system` step uses signed distribution
packages with noninteractive sudo only for missing packages. The selected
Cloud image already has these host packages. On another trusted Linux host
with equivalents installed omit `--system`. Use a normal user.
Use only owner-approved Android licence terms. No automatic licence acceptance.

No new variables are required. Optional `EATLAND_CHROMIUM` defaults to
`chromium`. `EATLAND_CACHE` defaults to `/workspace/scratch/eatland/linux-x86_64`
under /workspace and `$HOME/.cache/eatland/linux-x86_64` elsewhere.
Keep it private, outside Git, on an executable filesystem. Entrypoints set
PATH, JAVA_HOME, ANDROID_HOME, ANDROID_SDK_ROOT, PUB_CACHE, GRADLE_USER_HOME,
npm_config_cache and the generator path. SDKs, Gradle distributions, Maven
artifacts and Pub packages share this trusted local cache. No npm dependency
install is needed. The CI archive pins and download verifier are reused.
Archive hashes and installed file seals detect damage. Setup quarantines a
damaged installation and restores that component. When a dependency fails
verification, isolate the single affected module or package before rerunning
setup. Never approve new checksums automatically. Local seals cannot make
an untrusted cache safe.

Gradle strict verification, both Pub locks, dependency inventory and
[licence review](THIRD_PARTY_NOTICES.md) still apply. Only the reviewed
[bootstrap procedure](DEVELOPMENT.md) may change locks. Cache receipts
include platform, build rules, contracts and dependency inputs. Editing Dart
sources triggers new checks while preserving dependency reuse.

## Daily workflow

Run `./scripts/dev/preflight.sh PROFILE` from the repository. Default is full.

| Profile | Required work |
| --- | --- |
| quick | Diff, public index, contract, Python suites, double SDK generation, Dart build and analysis, Flutter formatting, analysis and tests |
| full | Quick plus universal and split APKs, storage runtime, Web, Telegram, resolved graphs, inventory, SBOM and live OSV |
| runtime | Quick plus instrumented APK and clean API 36 x86_64 AVD |
| cold | Full after installing into an empty disposable cache |
| offline | Warm build and tests with locked offline Pub and Gradle, isolated network namespaces and loopback. Excludes OSV and runtime |

Setup primes dependencies by running the build suite without live OSV.
Runtime requires /dev/kvm read/write, emulator acceleration and free ports
5554 and 5555. The shared storage test uses an owned ADB server and a fresh
headless AVD, enables airplane mode and executes StorageChecks and storage-ui.
The same temporary certificate covers the APK sequence. The temporary home
and key are removed on normal completion. Discard interrupted setup work
before snapshotting. Physical ARM, backup, device transfer and 16 KiB runtime
require separate device evidence. A 16 KiB ELF check covers alignment only.
The universal SQLCipher debug APK limit is 90,000,000 bytes for all three ABIs.
The target remains 70,000,000 bytes.

Offline requires a successful warm resolution for the same inputs and
permission to create user and network namespaces. No network fallback.
Run full separately for current vulnerability results. An unavailable
required step prevents success. Exit codes are 0 for profile success,
1 for failure, 2 for usage and 3 for blocked prerequisites.

The candidate includes tracked edits and all nonignored untracked files.
Run from an up-to-date origin/main base and inspect status first. Preflight
creates a temporary index, exports the tree, checks input hashes after builds
and recomputes the original candidate. Review the printed directory under
`artifacts/preflight/`. Use `./scripts/dev/verify-environment.sh DIRECTORY`
to recheck checksums and candidate identity. Re-run after edits. Local
evidence is unsigned. Keep independent GitHub checks and both owner approvals.

Compare seconds per lane, maximum child RSS, cache size, net archive growth,
download byte counts and boot time for setup, warm and edited-source runs.
Archive growth excludes transient traffic and native package manager traffic.
Products are in android/, web/ and telegram/. Review the status before use.

## O1.2 handoff

Extend the existing guest-scoped repository and add synthetic Flutter and
instrumentation tests. Run quick during editing and full before submission.
For future host integration tests, run
`python3 scripts/dev/workload.py 1000 COMMAND [ARGS...]`. The command receives
EATLAND_FIXTURE (loopback GET endpoint) and EATLAND_ROWS. Supported counts
are 100, 1000, 5000, 10000 and 50000. The fixture has no production API or
credentials. The client contract and product roadmap remain unchanged.
