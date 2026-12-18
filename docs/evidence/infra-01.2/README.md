# INFRA-01.2 candidate register

**PARTIAL.** [BASE](https://github.com/RomanSachkovskiy/EatLand/commit/2255eefdc92efdcc31bfbbc33a7b0c1ac92f6277)
has TREE ce29cd21cf9f012900e6e704ff708888de656d89, 12 linear SSH signatures
and GitHub Verified results. Ruleset 29729438 was active with no bypass.
Candidate hosted checks, products, latency and independent acceptance are pending.

## Predecessor measurements

[API samples](baseline.csv) use the Actions runs, jobs and artifacts endpoints
for BASE, attempt 1. Profile labels come from the owner audit. Runner time
sums job intervals including emulator wait. The latest [run](https://github.com/RomanSachkovskiy/EatLand/actions/runs/49928702442)
has [jobs](https://api.github.com/repos/RomanSachkovskiy/EatLand/actions/runs/49928702442/jobs)
and [artifacts](https://api.github.com/repos/RomanSachkovskiy/EatLand/actions/runs/49928702442/artifacts).
Substitute the CSV run ID for other samples.

| Cohort | Successes / attempts | Min / median / max seconds | Median runner minutes on success |
| --- | --- | --- | --- |
| Original overlapping checks | 1 pair | 518 | 15.12 |
| INFRA-01.1 push | 1 / 1 | 382 | 15.72 |
| Cold | 3 / 5 | 298 / 352 / 365 | 15.20 |
| Warm | 3 / 6 | 367 / 387 / 409 | 15.82 |
| INFRA-01.2 cold and warm | 0 runs | pending | pending |

Twelve attempts consumed 150.68 runner minutes. Overlap prevents causal
cache attribution. All six successful dispatches ended through runtime,
which waits for Android upload. Median cold/warm Android prepare took
61/89 s, serializers 38/40, locked Pub 11/12, APK 157/167 and upload 2/4.
The owner log review measured extraction 45–59 s vs download 6–10 s,
Maven restore and verification 16.66–30.07 s and post-APK runtime about
24–26 s. The fastest APK step alone took 122 s. No technical floor established.

## Product and reliability experiments

- The old APK transport ZIP was 158748604 bytes, SHA-256
  bd633a6bf15ee88a5b000696eb3e036c185063204ba6cbf0412eb3fdf5d912f1.
  The redirected binary download returned HTTP 403 here. Raw size and
  contents remain unverified. Run the stock control and the compressed
  candidate from the same SHA. Inspect bytes, MB, MiB, ZIP overhead, DEX,
  snapshots, fonts, assets and each native library. Embedded ELF debug
  sections count within libraries. Compare installation and transfer too.
- Keep all [Flutter debug targets](https://github.com/flutter/flutter/blob/3.50.3/packages/flutter_tools/lib/src/commands/build_apk.dart)
  and debug signing for eatland.client. Expect INTERNET and optional app
  receiver permission. Test the identical universal APK on x86_64 API 36.
  ARM execution is unverified. Split files stay on the probe runner.
  Above 70,000,000 bytes mark size PARTIAL and seek owner review. No
  release signing configuration is approved. Defer AOT, shrinking and AAB.
- SDK moves to Android, Web and Telegram via outputs. Four graphs move to
  audit and then into seven-day evidence with OSV responses. Runtime reads
  the Android product itself. Web smoke uses the packaged directory and
  Telegram runs installDist in check mode. All products are provisional
  until complete succeeds. See [download steps](../../DEVELOPMENT.md).
- Four reported 429s involved Generator and one involved Kotlin BOM HEAD.
  Only public-tree now needs Generator in checks. Recheck its digest even
  on a hit. HTTPS tool downloads retry transient failures at most three
  times with jitter and bounded Retry-After. Telegram retries one explicit
  Central 429 before tasks. Gradle does not expose response headers here.
  Independent setup directories and process groups prevent sibling cleanup
  races. Hosted 429 recurrence and cancellation remain to be measured.
- Pinned checkout, cache and upload action.yml declare node20. Track
  compatibility with runner Node migration and review replacement SHAs
  separately. No action upgrades or new grants in this candidate.

## Decision log

Use [the probe protocol](../../CI_PERFORMANCE.md) before tuning heap, GC,
Kotlin daemon, parallel execution or configuration cache. Fresh verified
archives avoid trusting extracted code. Repacking as zstd, prewarming an
OCI image and caching transforms require file/link/mode provenance and a
measured extraction or compiler win. Shared serializers would put Flutter
setup before fan-out. Keep local generation pending a timed comparison.
A persistent host or remote build cache could save setup at the cost of
isolation, administration and cache poisoning controls. Larger CPUs may
reduce compilation but cannot remove the observation window. Check KVM
and current rates separately. No paid resources or registries enabled.

## Local corrections for independent review

See the [correction report, acceptance matrix and limits](AUDIT-REVIEW.md).
The corrected tree requires an independent review and a separate authorized
publication before any hosted result or performance target can be recorded.
