# EatLand handoff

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
  O1.1 adds an Android guest shell and a local profile candidate. P08 is separate.

## Android offline core

The default Android build offers read-only guest navigation. It cannot save a
profile until the encrypted adapter is verified. Web keeps its initial provider
probe. Android probes only on request, and an empty origin displays the
unavailable state locally. Flutter tests inject synthetic repositories.

On an isolated hosted runner without signing bindings, set
`ORG_GRADLE_PROJECT_eatlandSqlCipherCandidate=true` for the debug candidate.
Follow [dependency bootstrap](DEVELOPMENT.md) with the flag set for resolution
and build. Review the debug and instrumentation graphs, locks, verification
metadata, licenses and OSV before accepting a new graph. The existing lock and
verification files cover the default build only. Do not relax strict mode.

With reviewed inputs, run Dart formatting, analysis, Flutter tests and the
normal checks. Build the candidate and its debug Android test APK. Install both
on a disposable emulator and run
`adb shell am instrument -w eatland.client.test/eatland.client.StorageChecks`.
Require result PASS and final code -1. Test clean offline launch, synthetic
profile creation, force-stop, reopening, editing, confirmed reset and a fresh
guest. Verify process network traffic, merged backup rules, device transfer,
temporary files, three ABIs, 16 KiB compatibility and universal APK bytes
separately. Host SQL tests cover schema semantics only.

Before enabling real inputs, verify the driver and move the reviewed adapter
to the production source set. Keep the guest repository boundary for O1.2.
Future features must receive the guest scope and cannot write across guests.
No sync, catalogue, export or online account linking is enabled.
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
