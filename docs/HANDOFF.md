# EatLand handoff

## Current stage

- Public repository is `RomanSachkovskiy/EatLand`.
- INFRA-01 has an independent technical recommendation. Formal acceptance is pending.
- Published main is a41fed0ecac60c92e0e553f2847261591edfccc4 and GitHub Verified.
- [Run 50371775757](https://github.com/RomanSachkovskiy/EatLand/actions/runs/50371775757)
  passed Web, Telegram, the Flutter engine byte checks and the Android JNI
  manifest and alignment checks. Packaging stopped when keytool could not
  export a certificate from the assumed default debug keystore path.
- The candidate uses one temporary CI debug keystore for both signing and
  certificate verification. APK installation, Android runtime and live OSV
  await a new hosted run. P08 has not started.
- See [measurements and remaining decisions](evidence/infra-01.2/README.md).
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
