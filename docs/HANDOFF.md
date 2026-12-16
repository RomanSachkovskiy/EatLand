# EatLand handoff

## Current stage

- Public repository is `RomanSachkovskiy/EatLand`.
- INFRA-01 has a green strict CI baseline and awaits formal acceptance.
- Reviewed TIP is `1545b56e68c5b887f003140bdb19f5e3b815c76e`.
- Reviewed TREE is `4c86a5faf6ff819b86f9d2153d2527ba933fbc1f`.
- GitHub Actions run `49565086723` verified that published tree.
- The seven-commit reviewed history is linear and SSH signed.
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
- Verify dependency and toolchain changes against the exact published inputs.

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
- Before the first release, review the concrete storage adapter and notices.
- Production artifact deletion requires separate owner authorization.
- Dependency bootstrap artifacts expire after seven days and remain temporary.
- Main has no configured rulesets at the reviewed state. The proposal awaits approval.

## Boundaries

- Client systems consume the allowed API only.
- Private implementation, materials and credentials remain outside EatLand.
- Product planning, live Telegram integration and payments are later work.
- No production release is part of INFRA-01.
- Vault environment isolation and one-time approval strengthening are due before P17.
- Source licence and formal acceptance decisions belong to the owner.

## Reading order

1. `AGENTS.md` and this handoff.
2. `docs/evidence/infra-01/FINAL_VERIFICATION.md` and its matrix.
3. `docs/DEVELOPMENT.md` for setup, checks and Android runtime feasibility.
4. `docs/RELEASE_RETENTION.md` and `docs/THIRD_PARTY_NOTICES.md` before release work.
5. `docs/API_IMPORT.md` and `docs/SECURITY.md` for contract and Git operations.
