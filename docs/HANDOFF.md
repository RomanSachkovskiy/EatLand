# EatLand handoff

## Current stage

- Public repository is `RomanSachkovskiy/EatLand`.
- INFRA-01 remains open for additional verification and owner acceptance.
- Reviewed TIP is `31a94979cea700722497b72f2a2ddb25ec0f8ad0`.
- Reviewed TREE is `f1e8fbf8a0f51645d91618a9a77c3ade7c55f038`.
- GitHub Actions run `49729892958` verified that published tree.
- The eight-commit reviewed history is linear and SSH signed.
- Use current remote refs and index state at session start.
- New candidates need local checks and a fresh CI result after publication.

## Verified baseline

- The approved five-file OpenAPI 1.0.0 transfer is byte-for-byte verified.
- Both SDK generations were compared, built and checked.
- Flutter formatting, analysis and tests passed.
- Web built and Chromium smoke passed at 390 and 1280 pixels.
- Android debug APK assembled. Runtime on an emulator or device is untested.
- Telegram JVM build, tests and offline `--check` passed.
- OSV checked 149 resolved versions with zero findings for that run.
- All 18 infrastructure tests passed on the reviewed hosted run.
- The additional candidate adds a manual Android runtime workflow.
- Run the smoke workflow for the same SHA as the new strict checks after approved publication.
- The candidate audit compares live dependency coordinates to the reviewed inventory.
- Read the additional report for local results and remaining hosted checks.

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
- Main has no configured rulesets at the reviewed state. The proposal awaits approval.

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
2. `docs/evidence/infra-01/ADDITIONAL_VERIFICATION.md` and `MATRIX.md`.
3. `docs/DEVELOPMENT.md` for setup, checks and Android runtime dispatch.
4. `docs/RELEASE_RETENTION.md` and `docs/THIRD_PARTY_NOTICES.md` before release work.
5. `docs/API_IMPORT.md` and `docs/SECURITY.md` for contract and Git operations.
