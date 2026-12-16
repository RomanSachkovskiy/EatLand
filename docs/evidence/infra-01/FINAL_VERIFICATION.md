# INFRA-01 verified baseline and final correction

The reviewed published baseline is `RomanSachkovskiy/EatLand:main`, commit
`1545b56e68c5b887f003140bdb19f5e3b815c76e`, Git tree
`4c86a5faf6ff819b86f9d2153d2527ba933fbc1f`. GitHub API confirmed that exact
head and its Verified status. The latest main push in the review returned
[run 49565086723](https://github.com/RomanSachkovskiy/EatLand/actions/runs/49565086723)
with status `completed` and conclusion `success` on that SHA. The seven
commits are linear. GitHub Verified and the approved EatLand SSH signature
were verified for all seven.

| Check on the reviewed baseline | Result |
| --- | --- |
| Public-tree scan, 18 infrastructure tests, owner history, API transfer | PASS |
| Pinned tools, locks, SDK reproducibility, Dart/Kotlin SDK checks | PASS |
| Flutter format, analyze, tests and Web build | PASS |
| Chromium Web smoke at 390 and 1280 pixels | PASS |
| Android debug APK build | PASS |
| Android emulator or device runtime | NOT RUN |
| Telegram build, checks and offline startup | PASS |
| Flutter, Android and Telegram graph boundaries and OSV audit | PASS |

The strict runner queried OSV on 15 December 2026 for 149 resolved
package versions, reconstructed from the two Pub locks and the selected
Android/JVM Gradle configurations. The source was the OSV batch query
API. The run returned zero findings. That is a point-in-time result for
known published advisories for the queried coordinates. It does not cover
unreported issues, all platform tooling, or the safety of EatLand code.
A missing or failed query does not pass the audit.
[OSV API](https://google.github.io/osv.dev/api/)

The final correction documents [retention](../../RELEASE_RETENTION.md),
[licence and notice findings](../../THIRD_PARTY_NOTICES.md) and the
[proposed main Ruleset](../../MAIN_RULESET.md). GitHub returned zero
repository Rulesets, zero effective branch rules and `protected: false`
for `main`. Android runtime feasibility is documented in
[development](../../DEVELOPMENT.md), with actual launch tracked separately.
The original [contract record](../../API_IMPORT.md) remains authoritative.
The [52-requirement matrix](MATRIX.md) includes open items.

Historical evidence remains in the same directory. This baseline predates
the documentation correction and does not attest to its commit or tree.
After separate owner approvals for signing and pushing the correction,
record the new Verified TIP, exact TREE and its own completed run in the
acceptance report. Formal closure requires the owner's decision.
