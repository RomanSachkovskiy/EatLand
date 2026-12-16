# INFRA-01 task matrix

Build and CI results refer to the [verified baseline](FINAL_VERIFICATION.md)
at `1545b56e68c5b887f003140bdb19f5e3b815c76e`, tree
`4c86a5faf6ff819b86f9d2153d2527ba933fbc1f`, run `49565086723`.
Documentation and policy rows describe the follow-up correction. Its own
published CI result is a separate acceptance input.

| § | Area | Status | Current evidence or remaining work |
| --- | --- | --- | --- |
| 1 | Goal | PASS | Signed client infrastructure published and strict hosted CI passed on the reviewed baseline |
| 2 | Project state | PASS | Client boundary observed and closed work preserved |
| 3 | Existing Cloud | PASS | Restricted policy and variable bindings observed |
| 4 | Prerequisites | PASS | Public origin and final main checked by exact SHA/TREE; clean starting checkout |
| 5 | Architecture | PASS | Flutter, Android and Telegram dependency graph boundary guards passed |
| 6 | Closed logic | PASS | Published CI scanned all 83 baseline paths and verified the approved contract |
| 7 | Signing configuration | PASS | Existing cloud-personal key verified and used; all four bindings preserved |
| 8 | Bundle format | PASS | Strict parsing and synthetic encrypted-key loading tested |
| 9 | Secret use | PASS | Heavy work ran on read-only GitHub-hosted CI; signing stayed in the signing task |
| 10 | Signing helper | PASS | Reviewed persistent helper installed; local identity and authorized real message signature verified |
| 11 | Trust model | PASS | Independent fingerprint and synthetic identity/key mismatch checks |
| 12 | Git rules | PASS | Separate commit and push approvals honored for the seven published changes |
| 13 | Root commit | PASS | Separately approved signed root published and Verified, with no parent |
| 14 | Successor | PASS | Six signed successors and the linear history verified end to end |
| 15 | Signer tests | PASS | 18 regression tests and separately authorized real message signature passed |
| 16 | Public contract | PASS | Approved OpenAPI SHA-256 and exact three GET operations confirmed |
| 17 | Transfer | PASS | Owner-approved ZIP SHA-256 and exact five ordinary entries verified |
| 18 | Import | PASS | Strict CI verified all five previously approved source files; correction preserves exact bytes |
| 19 | Contract validation | PASS | Actual fixture schema, manifest metadata, structural policy and pinned CLI schema check passed |
| 20 | Structure | PASS | Flutter, Telegram, contracts, scripts, docs and CI directories |
| 21 | Tool versions | PASS | Pinned tools installed and verified in final strict CI |
| 22 | Cloud setup | PASS | GitHub-hosted setup and lock bootstrap executed without signing bindings |
| 23 | Dart SDK | PASS | Strict analysis and generated Dart client compilation passed on published CI |
| 24 | Kotlin SDK | PASS | Kotlin generated SDK compiled and passed strict dependency verification |
| 25 | Generated storage | PASS | Two independent SDK generations matched in strict CI |
| 26 | Contract tests | PASS | Flutter and Kotlin contract fixtures passed in hosted strict CI |
| 27 | Flutter shell | PASS | Strict Flutter format, analysis, test, Web and Android build passed |
| 28 | UX directions | PASS | Recorded in public client roadmap |
| 29 | Android | PARTIAL | Strict debug APK built; hosted emulator path is feasible, actual runtime not run |
| 30 | Web | PASS | Strict Web build and Chromium smoke passed at 390 and 1280 pixels |
| 31 | Telegram | PASS | Strict Kotlin check and build, contract fixtures and offline startup passed |
| 32 | Client security | PASS | Fixture-based provider, origin, redirect and malformed-response guard tests passed |
| 33 | Dependencies | PASS | Locks and dependency verification passed; OSV checked 149 resolved versions with zero findings on the recorded date |
| 34 | Public repository guard | PASS | Staged-equivalent scanner and synthetic secret, URL and architecture cases |
| 35 | Licence | PASS | 149 dependency licences and current vendored obligations reviewed; source licence and binary packaging gate documented |
| 36 | GitHub Actions | PASS | Both strict CI jobs and all required steps passed on the reviewed published TIP |
| 37 | CI signature | PASS | All seven baseline commits GitHub Verified, linear and cryptographically verified with the approved key |
| 38 | Main protection | PARTIAL | Zero repository and effective rulesets; branch unprotected; main ruleset proposed for separate approval |
| 39 | Retention | PASS | Five-build component limits and fail-safe adapter requirements documented; deletion awaits approval |
| 40 | Documentation | PASS | Agent instructions, handoff, roadmap, development and release gates updated |
| 41 | README | PASS | README describes verified baseline, current workflow and unresolved checks |
| 42 | Positive checks | PASS | Strict CI passed public tree, 18 tests, both SDKs, Flutter, Web smoke, Android APK, Telegram and audit |
| 43 | Negative checks | PASS | CI passed the implemented synthetic contract, signer and client refusal scenarios |
| 44 | Evidence | PASS | Final verification binds exact published tree and CI run; historical evidence retained |
| 45 | Scope | PASS | Client infrastructure only |
| 46 | Economy | PASS | Existing repository, Cloud and key reused, independent work continued |
| 47 | First commit preparation | PASS | Initial staged tree and separate signing and publication approvals recorded |
| 48 | Post-commit | PASS | Each authorized baseline commit verified before its separate push |
| 49 | Post-push | PASS | Published baseline main, GitHub Verified, exact tree and successful strict CI confirmed |
| 50 | Independence | PENDING | Final correction needs its own signed publication and CI; formal acceptance is the owner's decision |
| 51 | Report | PASS | Final verification report and all 52 matrix rows supplied |
| 52 | Final requirements | PENDING | Correction prepared for approval; new CI and owner acceptance remain separate |
