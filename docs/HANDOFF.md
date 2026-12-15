# EatLand handoff

## Current stage

- INFRA-01 is in progress.
- Public repository is `RomanSachkovskiy/EatLand`.
- The initial checkout was on unborn `work`.
- GitHub and Git both confirmed that the remote was empty before implementation.
- Recheck remote and index state at session start.
- First publication requires an approved signed root and separate push approval.
- The approved distribution channel for the contract is the owner.

## Changes in this checkout

- Independent helper for Personal Signing v2, with a bootstrap digest.
- Synthetic root and successor signing tests use temporary local remotes.
- Public API transfer verification and two-run SDK generator.
- Shared Flutter Android/Web shell and isolated Telegram JVM project.
- Pinned Gradle wrappers, initial CI workflow and public-tree scan.
- Public project documentation and evidence tracking.

## Contract and client checks

- The approved five-file OpenAPI 1.0.0 transfer is imported byte for byte.
- Read `docs/API_IMPORT.md` for the immutable ZIP and manifest checks.
- Review new contract versions against the independent trust record.
- Run the same verified generator twice and compare the SDK output.
- Build the generated SDKs and run current client tests against the transferred
  fixtures in GitHub Actions without personal signing bindings.

## Build gate

- Run tool setup and all heavyweight checks on GitHub-hosted runners.
- Confirm SDK archives, exact tool versions and compatibility.
- Run the manual bootstrap on signed main and review its lock artifacts.
- Run the Flutter, Kotlin, Android, Web and SDK checks in README.
- Use isolated synthetic data for smoke and negative tests.
- Record Android APK and Android runtime outcomes separately.
- Check actual dependency graphs, third-party notices and vulnerabilities.

## Signing and publication

- Use only the existing EatLand key and approved identity.
- Install a reviewed helper outside the repository before signing.
- Bootstrap identity only inside the confirmed EatLand repository.
- Do the separately authorized message signature check.
- Report BASE, TREE, checks and proposed title before commit approval.
- Recheck remote BASE and TREE before the one signed commit.
- Verify TIP, TREE, parents, message, identity and signature.
- Present TIP and wait for a separate push approval.
- Verify remote main, GitHub Verified and the actual CI outcome after push.

## Boundaries

- Client systems consume the allowed API only.
- Private implementation, materials and credentials remain outside EatLand.
- Product planning, live Telegram integration and payments are later work.
- No production release is part of INFRA-01.
- Vault environment isolation and one-time approval strengthening are due before P17.
- License and ruleset decisions belong to the owner.

## Reading order

1. `AGENTS.md` and this handoff.
2. `docs/API_IMPORT.md` when the package arrives.
3. `docs/DEVELOPMENT.md` for setup and checks.
4. `docs/SECURITY.md` before working with Git signing.
5. `docs/evidence/infra-01/CI_READY.md` for current verification status.
