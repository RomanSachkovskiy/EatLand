# INFRA-01.1 • Full-cycle performance

The target is 90 seconds from creation through final confirmation including
runtime. Preserve all independent checks for every SHA. Report any material
regression with timings, the cause and safe alternatives. Formal INFRA-01
acceptance remains with the owner.

## Measured baseline

Published SHA `f4fed2618f9b36799592b7cfa9125a7d90bb33be` and TREE
`ef6170093d1f9b916e5c81b775dc0ce64c06b363`. The two successful first
attempts overlapped on 2026-12-16 UTC. GitHub run creation to last update
includes coordination time. Runner time sums each job start to completion.

| Run / event | Job log | UTC interval | Job seconds | Delay after eligibility |
| --- | --- | --- | ---: | ---: |
| [49900923118](https://github.com/RomanSachkovskiy/EatLand/actions/runs/49900923118/attempts/1) push | [public-tree](https://github.com/RomanSachkovskiy/EatLand/actions/runs/49900923118/job/153787358506) | 20:46:34–20:46:41 | 7 | 3 |
| same | [clients](https://github.com/RomanSachkovskiy/EatLand/actions/runs/49900923118/job/153787473647) | 20:46:44–20:55:08 | 504 | 3 |
| [49900971080](https://github.com/RomanSachkovskiy/EatLand/actions/runs/49900971080/attempts/1) dispatch | [emulator](https://github.com/RomanSachkovskiy/EatLand/actions/runs/49900971080/job/153787549368) | 20:46:50–20:53:26 | 396 | 4 |

Strict 20:46:31–20:55:09 took 518 s. Runtime 20:46:46–20:53:26 took
400 s. The full window was 518 s with 907 runner-seconds (15.12 minutes).
The critical path was public-tree then clients. This is one pair, without
a managed project cache. Setup steps took about one second each. Scheduling
and provisioning cannot be individually inferred from these timestamps.

| Measured steps in order | Approximate seconds |
| --- | --- |
| clients setup tools, Android packages, version checks | 60, 4, 22 |
| SDK generation, Dart, Kotlin, app Pub | 7, 44, 55, 1 |
| format, analyze, tests, Web, Chromium | <1, 10, 15, 50, 5 |
| APK, Telegram, graphs and OSV, evidence | 177, 26, 23, 1 |
| emulator setup, Android packages, runtime tools | 50, 5, 38 |
| duplicate generation, Dart, debug APK, device scenario, evidence | 5, 36, 167, 83, 2 |

Step groups include downloads, extraction, JVM startup and configuration.
The baseline lacks independent intervals for those subtasks and for OSV
versus resolution. Do not assign the whole 83 s to boot. Archive evidence
from the Actions API follows.

| Artifact | ZIP bytes | SHA-256 |
| --- | ---: | --- |
| Dependency 17047357085 | 3279 | `0b49b4b8f08ca0783bba47d31baa5b1715e366514284ec3a629cdcdce44518c6` |
| Runtime 17048051251 | 3912 | `12efa9736832377f8f68bb46d453d6cdc25619e4d75f155ef303271042a82ea3` |

## Equivalence and evidence

Before, P and C mean checks/public-tree and checks/clients. R means
android-runtime/emulator. After, all jobs belong to [checks](../.github/workflows/checks.yml).
All existing rows passed on the baseline. Every hosted candidate result is
**pending**, including rows exercised locally. The [tool matrix](DEVELOPMENT.md)
and [complete input hashes](evidence/infra-01.1/INPUTS.sha256) apply throughout.
The evidence column identifies what to inspect on the new run.

| Check and input | Before step | After job and step | Tool and evidence / change |
| --- | --- | --- | --- |
| Indexed paths, bytes, secrets and client boundaries | P public | public-tree check_public | Python 3, index scan |
| Synthetic signing, contract and safety tests | P unittest | public-tree unittest | Python 3 and SSH, all 18 named results |
| Retention model | P retention | public-tree retention | Python 3 R01–R18, synthetic only |
| Owner identity, fingerprint, signatures and parents | P history and R | public-tree history | Git + SSH, full main ancestry including dispatch. External PR identity stays separate |
| Five files, manifest, three GETs, references, schemas and URLs | P contract | public-tree check_contract | Python 3 pinned transfer 1.0.0, unchanged bytes |
| Schema validation | C and R generation | public-tree generate-sdks | CLI 7.28.0 validate OpenAPI 3.0.3 |
| Dart reproducibility | C and R generation | public-tree generate-sdks | dart-dio 7.28.0, two fresh directories and recursive diff |
| Kotlin reproducibility | C and R generation | public-tree generate-sdks | kotlin jvm-okhttp4 7.28.0, same comparison |
| Resolution inputs and versions | C metadata and versions | public-tree metadata, android versions, telegram version | Reviewed lockfiles, XML, pinned wrappers, doctor and logs |
| Dart serializers, compilation and analysis | C Dart SDK | web and android resolve, web analyze and both builds | Dart 3.14.3 enforced SDK lock, fresh build_runner and dart analyze |
| Kotlin SDK compile and contracts | C Kotlin SDK | telegram compile | Kotlin 2.4.21 Gradle 8.14.4 :sdk:check and test tasks |
| Flutter lock | C Flutter Pub | web and android Pub | Flutter 3.50.3 --enforce-lockfile before --no-pub |
| Format lib and test | C format | web format | Dart 3.14.3 exit on changes |
| App analyzer | C analyze | web analyze | Flutter 3.50.3 analyzer output |
| Dart contracts and widget tests | C test | web test | Flutter 3.50.3 test count and outcomes |
| Web compilation | C Web | web build | Flutter 3.50.3 local resources |
| Browser UI 390 and 1280 px | C smoke | web Chromium | Hosted Chrome and unchanged web-smoke.mjs |
| Debug APK | C APK and R APK | android build | Flutter 3.50.3, AGP 9.1.1, Gradle 9.3.1, APK manifest |
| Telegram tests, assembly, offline startup | C Telegram | telegram compile | Gradle 8.14.4 check, build, run --args=--check in one invocation |
| Locked and verified Android and JVM graphs | C audit | android resolve and telegram compile | Strict Gradle resolution with unchanged init script and fresh JSON |
| Flutter and SDK graphs | C Pub and audit | web capture | Both Pub deps JSON files from enforced locks |
| Prohibited dependencies and exact inventory | C audit | audit verify | Four sealed graphs, Python 3, 82 Pub and 67 Maven |
| Live advisories | C audit | audit verify | OSV querybatch, 149 expected, inspect osv.json for completeness and findings |
| KVM, tools, device | R preflight/install | runtime acceleration/install | x86_64 API 36 r2, Emulator 37.3.10, adb 37.0.3, archive checksums |
| 1–2 emulator process, adb, boot | R smoke | runtime cold boot | checks.tsv and timestamps, no snapshot |
| 3–4 identity, permissions, installation and package | R smoke | runtime install | aapt2 36.0.0, adb and exact APK digest |
| 5–6 Activity, process, visible UI and unavailable backend | R smoke | runtime UI | adb and UI hierarchy |
| 7–8 stability and cleanup | R smoke | runtime observe | 15 s, PID, crash/ANR, cleanup, execution.txt |
| Evidence binding | C and R hash/upload | audit and runtime hash/upload | SHA256SUMS, SHA/TREE, run and attempt, seven days |
| Transfer and failure injection | new | public-tree verification tests | Python 3 synthetic payloads, cache scope, gates and OSV failures |
| Joint verdict | separate run review | complete | All six predecessors successful and identical producer and device manifest digests |

## Critical path and trust

Security checks precede generation. The two generator rounds run concurrently
in separate directories. SDK sources move once per consumer via a sealed
artifact. The Android, Web, Telegram and device jobs have separate fresh
workspaces. Each Flutter consumer generates its own serializers to avoid
moving mutable Pub state. The browser follows Web compilation. The Android
runner overlaps tool downloads and NDK extraction. The emulator cold boots
during the build. After all three build jobs, audit checks actual graphs
before querying OSV. It can overlap device observation. The final job
requires all six exact results, including the device and live audit.

Both old debug builds used the same checkout, SDK generation, Gradle inputs
and tool versions. The only origin difference was omitted versus explicit
empty. String.fromEnvironment defaults to empty in apps/eatland/lib/main.dart.
The shared invocation makes this explicit and disables only implicit Pub
fetches after locked resolution. Debug signing and ZIP metadata can vary
across machines. Compare variant, input hashes, package, permissions and
behavior across runs. Within a run require identical APK bytes.

Transfers expire in one day. Each manifest includes repository, ref, workflow,
SHA, TREE, run, attempt, producer and individual file hashes. The receiver
checks the current run's immutable named upload, successful producer upload
step, API ZIP digest, layout, variant and bytes before install. PR runs use
the API head and test the checked-out merge SHA. The final gate compares the
producer output with the consumed manifest. SDK and graph consumers verify
producer output hashes before use. Different attempts cannot share transfers.
After any partial failure rerun **all jobs** or dispatch a fresh run.
Concurrent runs use distinct names. GitHub artifact service and reviewed
workflow code remain trust assumptions. No privileged PR event or secrets.

## Profiles and tradeoffs

- **Verified inputs.** Main only, Linux X64, per-job schema v1 keys hash
  scripts, workflows, contract, build configuration, wrappers, locks and
  verification XML. Exact restore only. Rehash Flutter, JDK and generator
  archives before use. Wrong bytes cause fresh pinned downloads. Maven
  restores only XML-authorized SHA-256 blobs into the Gradle layout,
  reconstructing SHA-1 directory names. Reject links. Gradle still resolves
  and verifies live. No repository metadata, extracted tools, mutable Pub
  cache, daemon state, credentials, test outputs or OSV results are reused.
  Cache writers race only on immutable equivalent keys. A poisoned or
  incomplete hit may cost time until expiration or a schema bump.
- **Gradle.** Group compatible JVM tasks and reuse Android's local daemon
  where available. Fresh hosted workspaces avoid persisted test outputs.
  Configuration caching of project enumeration and live graph resolution
  needs compatibility proof. No remote compilation cache, transformations,
  APK reuse across runs or changes to heap, workers and parallelism without
  separate measurements and trusted output provenance. Keep wrapper ZIP
  verification. Unpacked distributions and Flutter engine state are mutable.
- **Device.** Preserve clean KVM boot and synthetic state. [Quick Boot](https://developer.android.com/studio/run/emulator-snapshots)
  would introduce stored app state and image, emulator and host dependencies.
  The three SHA-256 pins in android-runtime-tools.sh come from the baseline
  runtime archive manifest after Google SHA-1 checks. Both checks now apply.
  SDK and device archives stay fresh as their setup overlaps compilation.
- **Hidden download.** The app has no explicit NDK override. Android build
  tooling requested 28.2.13676358 during assembleDebug. Installation took
  about 14.2 s from 20:52:50.6 to 20:53:04.8 including unpacking. Preinstall
  r28c from Google, checking [metadata](https://dl.google.com/android/repository/repository2-1.xml)
  size 722261334 and SHA-1 plus the [independent SHA-256](https://github.com/conan-io/conan-center-index/blob/91293b3587f541b81d7371b91e1bdc6fb953cc19/recipes/android-ndk/all/conandata.yml).
  Confirm the new build log shows no second installation.
- **Environment.** [Baseline image](https://github.com/actions/runner-images/blob/ubuntu24/20261129.29/images/ubuntu/Ubuntu2404-Readme.md)
  had Chrome 158.0.8127.88, CMake 3.31.6, Python 3.12.3, gh 2.106,
  unzip 6, xz and zstd. Java 21.0.13+2 and CLI tools 12 differ from pins.
  Installed NDKs 27.3, 29 and 30 omit r28c. Matching package labels for
  platform 36, build tools and adb alone cannot authenticate extracted bytes.
  Keep pinned tools, hosted browser and runner libraries including libpulse.
  Record actual CPU, memory and disk for each image. A custom OCI image
  requires trusted layer digests, storage, download and extraction plus KVM
  access. No image built, no size or speed claim. Compare component costs first.
- **Capacity.** Standard public Ubuntu x64 only, nominal 4 CPUs and 16 GB.
  Parallelism can increase total minutes and cache transfer. No paid capacity
  enabled. [Linux larger runner rates](https://docs.github.com/en/billing/reference/actions-runner-pricing)
  at review were USD 0.022, 0.042 and 0.082 per minute for 8, 16 and 32 CPUs.
  These require eligible organization plans and separate approval.
- **Retention.** Temporary inputs and seven-day evidence stay outside the
  [five accepted builds per component](RELEASE_RETENTION.md) policy.

## Benchmark protocol

The initial hypothesis is 300–380 seconds if the APK path still takes
roughly 177 s plus setup, serializers, validation and coordination. Even
that one baseline step exceeds 90 s. Neither a speedup nor a lower bound
has been measured for the candidate. Main risks are archive transfer and
extraction, fresh Gradle builds, idle device time and additional scheduling.

After approved publication, record the initial push including cache misses.
Dispatch checks on the same main SHA with profile cold (no restore or save)
and normal (verify exact hits and bytes in each lane). Aim for three fresh
first attempts per profile. Separate mixed hits and record failures. Never
delete caches for a benchmark. Run the following separately per cohort.

```sh
env -u EATLAND_SIGNING_BUNDLE_V1 -u MOON_SIGNING_BUNDLE_V1 python3 scripts/ci/measure.py SHA RUN1 RUN2 RUN3
```

Record image, timestamps, profile, hit keys, raw and compressed cache bytes,
artifact digests, verification outcomes and per-step timings. Reconcile
API timestamps with logs for setup, download, extraction, generation, Gradle,
APK, boot, handoff and audit. Compare critical path, runner-minutes and
minimum/median/maximum successful wall time with sample counts. Include
failed runs in the report. Strict elapsed ends at audit, device elapsed at
runtime completion and full elapsed at final workflow update. Compare to
518 s using difference, percentage and ratio. Isolate changes with small
timed probes when possible. Disable any expensive cache that proves slower
after review. Synthetic tampering tests cover invalidation and recovery
logic separately from real hosted measurements. Review the [acceptance
procedure](ACCEPTANCE.md) before reporting readiness.
