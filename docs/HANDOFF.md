# EatLand handoff

## Android O1.3 candidate

See [offline planning and storage v4](O13.md). Run all seven checks and storage verify for the new candidate.

## Android O1.2 candidate

O1.2 adds personal recipes and lot inventory under the existing guest.
Check the [schema and reproduction notes](O12.md). The previous verified
runs below are historical evidence only. A new push must pass all seven
jobs including the storage instrumentation and offline UI round trip.
Inspect the runtime o12.txt receipt and the per-component build.json and
SHA256SUMS. A successful host build cannot establish device encryption,
migration, process death or reset behavior.

## Current stage

- Public repository is `RomanSachkovskiy/EatLand`.
- INFRA-01 and INFRA-01.2 are **ACCEPTED WITH EXCEPTIONS** at GitHub
  Verified SHA `ec48ed35e0c23fc77099df43883f26b4fe823c7b` and TREE
  `4c3236b6866a1293af87c16c121043eaacaa0953`.
  [Owner decision and matrices](evidence/infra-01.2/OWNER-ACCEPTANCE.md)
- Cold (355 s) and the repeated mixed-cache Normal (333 s) passed all seven
  jobs on that SHA. The initial push failed on recurring Maven Central 429
  after one authorized retry. The accepted universal debug APK is
  84,202,133 bytes with all three ABIs.
- CI uses one temporary debug key per attempt for APK signing and certificate
  verification. A fresh key prevents in-place updates across attempts.
- The temporary 85,000,000-byte universal debug APK limit expires when
  Android optimization starts or at first release, whichever is earlier.
  The 70,000,000-byte and 90-second targets move to the separate INFRA-01.3
  milestone. Independent Android ZIP and CanvasKit verification remains open.
- [Android Offline First B+](ANDROID_OFFLINE_FIRST_PLAN.md) is approved.
  O1.1 adds an Android guest shell and encrypted local profiles. P08 is separate.

## Android offline core

Android creates the guest on request and reopens its SQLCipher database on
subsequent launches. The random database secret is wrapped by Android Keystore.
The Android adapter is in the main source set. Web keeps its initial provider
probe. Android probes only on request. Do not copy the guest database between
installations. Loss of the device key requires the user to confirm a reset.
No sync, catalogue, export or online account linking is enabled.

Use the **Android encrypted profile** workflow on signed main. The default
`verify` mode builds with strict locks, runs native instrumentation on a clean
API 36 x86_64 emulator offline, and exercises the Flutter profile through two
force-stops, cancelled deletion, confirmed reset and guest rotation. It checks
SQLCipher ELF alignment for all three ABIs. The separate `resolve` mode produces
review inputs only. Review checksums, graph and licences before adopting changes.
[First device verification](https://github.com/RomanSachkovskiy/EatLand/actions/runs/51245984199/attempts/2).

The regular push checks open a guest on the exact distributed universal debug
APK. The owner-approved size ceiling for this SQLCipher build is 90,000,000
bytes with all three ABIs. Keep the 70,000,000-byte target. Real-device backup
and transfer behaviour and a 16 KiB runtime still require separate testing.
The guest repository remains the owner of the selected scope.

- Use current remote refs and index state at session start.
- New candidates need local checks and a fresh CI result after publication.

## Historical checks

- The approved five-file OpenAPI 1.0.0 transfer is byte-for-byte verified.
- Both SDK generations were compared, built and checked.
- Flutter formatting, analysis and tests passed.
- Web built and Chromium smoke passed at 390 and 1280 pixels.
- Android debug APK built and eight runtime assertions passed on API 36 x86_64.
- Telegram JVM build, tests and offline `--check` passed.
- OSV checked 149 resolved versions with zero findings for that run.
- All 18 infrastructure tests passed on the reviewed hosted run.
- R01–R18 passed on the same SHA.
- The combined workflow runs Android smoke and fresh graph audit before its final gate.
- Use fresh dispatches for cold and normal samples, with full checks each time.
- Compare runs using `scripts/ci/measure.py` and [CI performance](CI_PERFORMANCE.md).

## Git and CI

- Use the existing EatLand Personal Signing v2 helper and key.
- Author and committer use the approved local EatLand identity.
- Submit BASE, TREE, checks and title for separate commit approval.
- Recheck remote BASE and TREE before signing.
- Verify TIP, TREE, parent, message, identity and SSH signature.
- Present TIP and wait for separate approval to push.
- After push, verify remote main, GitHub Verified and the CI result for TIP.
- Run setup, SDK generation, heavy tests and builds on GitHub-hosted runners.
- Use the separate lock bootstrap only when updating reviewed locks.

## Release gate

- Android, Web and Telegram each have an independent limit of five accepted builds.
- Active, pinned and required rollback versions count and are protected.
- Apply deterministic selection and refuse uncertain deletions.
- R01–R18 exercise a synthetic reference registry. The permanent adapter gate remains open.
- Before the first release, review the concrete storage adapter and notices.
- Production artifact deletion requires separate owner authorization.
- Dependency bootstrap, runtime and audit evidence artifacts expire after seven days.
- Active Ruleset 29729438 protects main. Direct signed fast-forward pushes succeeded.

## Boundaries

- Client systems consume the allowed API only.
- Private implementation, materials and credentials remain outside EatLand.
- Product planning, live Telegram integration and payments are later work.
- No production release is part of INFRA-01.
- INFRA-00.1 is due before P17. Isolate the key from ordinary processes, bind one-time commit approval to BASE/TREE and push approval to BASE/TIP, and reject replay and parameter changes.
- Current approvals are procedural. The signing environment risk remains.
- Source licence and formal acceptance decisions belong to the owner.

## Reading order

1. `AGENTS.md` and this handoff.
2. `docs/evidence/infra-01/MATRIX.md` and `docs/CI_PERFORMANCE.md`.
3. `docs/DEVELOPMENT.md` for setup, checks and Android runtime.
4. `docs/RELEASE_RETENTION.md` and `docs/THIRD_PARTY_NOTICES.md` before release work.
5. `docs/API_IMPORT.md` and `docs/SECURITY.md` for contract and Git operations.
