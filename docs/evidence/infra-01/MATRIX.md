# INFRA-01 task matrix

Published results refer to HEAD `31a94979cea700722497b72f2a2ddb25ec0f8ad0`,
TREE `f1e8fbf8a0f51645d91618a9a77c3ade7c55f038`, run `49729892958`,
attempt 1, event `push`. Candidate verification is separate. Local tests,
static review, policy and owner decisions also have separate evidence.
[Additional verification](ADDITIONAL_VERIFICATION.md) · [Published run](https://github.com/RomanSachkovskiy/EatLand/actions/runs/49729892958)

| § | Area | Status | Current evidence or remaining work |
| --- | --- | --- | --- |
| 1 | Goal | BLOCKED | Published client infrastructure is green. Candidate Android runtime and strict CI await publication and dispatch. [Candidate report](ADDITIONAL_VERIFICATION.md) |
| 2 | Project state | PASS | Client boundary observed and closed work preserved [Handoff](../../HANDOFF.md) |
| 3 | Existing Cloud | PASS | Restricted policy and variable bindings observed [Handoff](../../HANDOFF.md) |
| 4 | Prerequisites | PASS | Local worktree started clean. GitHub main and fetched origin/main match the exact published SHA and TREE. [Candidate report](ADDITIONAL_VERIFICATION.md) |
| 5 | Architecture | PASS | Flutter, Android and Telegram dependency graph boundary guards passed [Contracts and guards](ADDITIONAL_VERIFICATION.md) |
| 6 | Closed logic | PASS | Staged candidate scan and approved contract check. [Candidate report](ADDITIONAL_VERIFICATION.md) |
| 7 | Signing configuration | PASS | Existing cloud-personal key verified and used; all four bindings preserved [Signing](../../SECURITY.md) |
| 8 | Bundle format | PASS | Strict parsing and synthetic encrypted-key loading tested [Signing](../../SECURITY.md) |
| 9 | Secret use | PASS | Heavy work ran on read-only GitHub-hosted CI; signing stayed in the signing task [Signing](../../SECURITY.md) |
| 10 | Signing helper | PASS | Reviewed persistent helper installed; local identity and authorized real message signature verified [Signing](../../SECURITY.md) |
| 11 | Trust model | PASS | Independent fingerprint and synthetic identity/key mismatch checks [Signing](../../SECURITY.md) |
| 12 | Git rules | PASS | Separate commit and push approvals preserved for the eight published commits. [Git policy](../../SECURITY.md) |
| 13 | Root commit | PASS | Separately approved signed root published and Verified, with no parent [Published history](https://github.com/RomanSachkovskiy/EatLand/commits/31a94979cea700722497b72f2a2ddb25ec0f8ad0/) |
| 14 | Successor | PASS | Seven signed successors and one root. Full owner history reverified locally and against GitHub Verified. [Published history](https://github.com/RomanSachkovskiy/EatLand/commits/31a94979cea700722497b72f2a2ddb25ec0f8ad0/) |
| 15 | Signer tests | BLOCKED | Hosted baseline 18/18. Candidate local 15/18 with three blocked by socket policy. Strengthened tests await hosted CI. [Candidate report](ADDITIONAL_VERIFICATION.md) |
| 16 | Public contract | PASS | Approved OpenAPI SHA-256 and exact three GET operations confirmed [API import](../../API_IMPORT.md) |
| 17 | Transfer | PASS | Owner-approved ZIP SHA-256 and exact five ordinary entries verified [API import](../../API_IMPORT.md) |
| 18 | Import | PASS | Strict CI verified all five previously approved source files; correction preserves exact bytes [API import](../../API_IMPORT.md) |
| 19 | Contract validation | PASS | Actual fixture schema, manifest metadata, structural policy and pinned CLI schema check passed [Hosted test](https://github.com/RomanSachkovskiy/EatLand/actions/runs/49729892958) |
| 20 | Structure | PASS | Flutter, Telegram, contracts, scripts, docs and CI directories [Handoff](../../HANDOFF.md) |
| 21 | Tool versions | PASS | Pinned tools installed and verified in final strict CI [Hosted test](https://github.com/RomanSachkovskiy/EatLand/actions/runs/49729892958) |
| 22 | Cloud setup | PASS | Pinned tools and separate lock bootstrap ran on hosted Actions. New emulator installation awaits runtime CI. [Development](../../DEVELOPMENT.md) |
| 23 | Dart SDK | PASS | Strict analysis and generated Dart client compilation passed on published CI [Hosted test](https://github.com/RomanSachkovskiy/EatLand/actions/runs/49729892958) |
| 24 | Kotlin SDK | PASS | Kotlin generated SDK compiled and passed strict dependency verification [Hosted test](https://github.com/RomanSachkovskiy/EatLand/actions/runs/49729892958) |
| 25 | Generated storage | PASS | Two independent SDK generations matched in strict CI [Hosted test](https://github.com/RomanSachkovskiy/EatLand/actions/runs/49729892958) |
| 26 | Contract tests | PASS | Flutter and Kotlin contract fixtures passed in hosted strict CI [Hosted test](https://github.com/RomanSachkovskiy/EatLand/actions/runs/49729892958) |
| 27 | Flutter shell | PASS | Strict Flutter format, analysis, test, Web and Android build passed [Hosted test](https://github.com/RomanSachkovskiy/EatLand/actions/runs/49729892958) |
| 28 | UX directions | PASS | Recorded in public client roadmap [Roadmap](../../ROADMAP.md) |
| 29 | Android | BLOCKED | Baseline debug APK built. New runtime workflow exists and awaits publication and dispatch on the candidate SHA. [Candidate report](ADDITIONAL_VERIFICATION.md) |
| 30 | Web | PASS | Strict Web build and Chromium smoke passed at 390 and 1280 pixels [Hosted test](https://github.com/RomanSachkovskiy/EatLand/actions/runs/49729892958) |
| 31 | Telegram | PASS | Strict Kotlin check and build, contract fixtures and offline startup passed [Hosted test](https://github.com/RomanSachkovskiy/EatLand/actions/runs/49729892958) |
| 32 | Client security | PASS | Fixture-based provider, origin, redirect and malformed-response guard tests passed [Hosted test](https://github.com/RomanSachkovskiy/EatLand/actions/runs/49729892958) |
| 33 | Dependencies | BLOCKED | Baseline strict locks and 149 OSV results passed. Candidate lock and inventory sets match locally. Changed audit requires a live hosted rerun. [Candidate report](ADDITIONAL_VERIFICATION.md) |
| 34 | Public repository guard | PASS | Full index scanner and synthetic URL, contract and secret checks passed locally. [Candidate report](ADDITIONAL_VERIFICATION.md) |
| 35 | Licence | PASS | Exactly 149 coordinates match the reviewed licence inventory. Source licence awaits owner and binary notices are a release gate. [Notices](../../THIRD_PARTY_NOTICES.md) |
| 36 | GitHub Actions | BLOCKED | Both baseline jobs completed successfully. Changed workflows await hosted execution on the signed candidate SHA. [Published run](https://github.com/RomanSachkovskiy/EatLand/actions/runs/49729892958) |
| 37 | CI signature | PASS | All eight baseline commits GitHub Verified, linear and cryptographically verified locally with the approved key. Candidate signature pending commit approval. [Candidate report](ADDITIONAL_VERIFICATION.md) |
| 38 | Main protection | PENDING_OWNER | Zero repository and effective rulesets. Main is unprotected. Activation and later verification require approval. [Ruleset](../../MAIN_RULESET.md) |
| 39 | Retention | PASS | Five-build policy specified and tested by synthetic R01–R18. Connecting and validating a real storage adapter is a separate first-release gate. [Retention](../../RELEASE_RETENTION.md) |
| 40 | Documentation | PASS | Handoff and development instructions distinguish published evidence from prospective checks. [Handoff](../../HANDOFF.md) |
| 41 | README | PASS | README describes verified baseline, current workflow and unresolved checks [README](../../../README.md) |
| 42 | Positive checks | BLOCKED | Baseline hosted checks passed. Candidate rerun, Android runtime and live OSV remain pending. [Candidate report](ADDITIONAL_VERIFICATION.md) |
| 43 | Negative checks | BLOCKED | Baseline hosted refusal tests passed. Candidate has 15 passing locally and awaits the three socket-dependent checks and hosted regression suite. [Candidate report](ADDITIONAL_VERIFICATION.md) |
| 44 | Evidence | PASS | Published evidence retained. Candidate inputs carry SHA-256 hashes, candidate CI and artifacts are explicitly pending. [Executable inputs](ADDITIONAL_INPUTS.sha256) |
| 45 | Scope | PASS | Client infrastructure only [Handoff](../../HANDOFF.md) |
| 46 | Economy | PASS | Existing repository, Cloud and key reused, independent work continued [Handoff](../../HANDOFF.md) |
| 47 | First commit preparation | PASS | Initial staged tree and separate signing and publication approvals recorded [Initial CI checkpoint](CI_READY.md) |
| 48 | Post-commit | PASS | Each authorized baseline commit verified before its separate push [Published history](https://github.com/RomanSachkovskiy/EatLand/commits/31a94979cea700722497b72f2a2ddb25ec0f8ad0/) |
| 49 | Post-push | PASS | Published main, GitHub Verified, exact tree and successful run 49729892958 checked. [Published run](https://github.com/RomanSachkovskiy/EatLand/actions/runs/49729892958) |
| 50 | Independence | PENDING_OWNER | Final acceptance requires matching published SHA, passing hosted verification and owner decision or explicit agreement on remaining limits. [Candidate report](ADDITIONAL_VERIFICATION.md) |
| 51 | Report | PASS | Additional report and all 52 matrix rows supplied. [Candidate report](ADDITIONAL_VERIFICATION.md) |
| 52 | Final requirements | PENDING_OWNER | Separate commit and push approvals, hosted results and independent acceptance remain open. [Candidate report](ADDITIONAL_VERIFICATION.md) |
