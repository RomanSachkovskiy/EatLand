# Strict CI after importing the reviewed dependency locks

GitHub Verified confirmed `596ed6d409e6a1e174744f0de392ee7bfb4e179e`
and tree `944b7b0e95e470259261ecad399863b07dcc1af0` on `main`.

Run `49532206550` passed the public tree, 18 tests, owner signature and
approved contract. The client job passed the reviewed-lock gate, pinned tool
installation, tool version checks, and two independent SDK generations.
The Dart build runner completed before `dart analyze` returned exit code 2.
The two diagnostics in generated `DefaultApi` were unused imports for
`JsonObject` and `Problem`. Flutter client verification, Web smoke, Telegram
build and the live dependency audit were skipped on that run.

The next candidate uses a template derived from the same verified CLI JAR
for the exact approved contract. It imports the serializer and the three
success models used in the Dart API. The generator still produces and
exports Problem Details. The contract, locks and analyzer settings are
preserved. The corrected generation and analysis require a new strict CI run.

Run `49535541194` checked signed commit `9ecb95dd0d8e37656840aa5428156c81c8e41c74`.
The first client attempt stopped on HTTP 429 while installing tools. Attempt 2
finished provisioning and both SDK generations. Dart analysis then found that
the template omitted the generated helper for the UUID path parameter.
The amended candidate restores that helper import. Independent client checks
now report their own results after their prerequisites pass, while a failed
format, analysis, test, build or audit still fails the job.

Run `49543973340` on GitHub Verified commit
`abb07b973b6f43eae815844e9f919b9261440b96` passed the public tree, owner
signature, contract, reproducible SDK generation and full Dart SDK analysis.
Gradle then rejected the POM for `org.jetbrains.kotlinx:kotlinx-coroutines-bom:1.8.0`
because the Telegram verification metadata did not include it. The candidate
pins the exact published Maven Central SHA-256 after matching byte-for-byte
downloads from Maven Central and the Gradle Plugin Portal. The other
verification settings and lockfiles are unchanged. The workflow gives Dart and
Kotlin SDK checks independent prerequisites so each client path can report
where it stops.

Run `49561271230` on GitHub Verified commit
`dad9b27f7b5942fc009d0ef0690555ff15a65693` passed strict Dart and Kotlin SDK
checks, Flutter tests, Flutter Web build, Android debug APK build, and the
Telegram build and offline startup check. The Android runtime smoke remains
separate. Four checks failed:

- The pinned Dart formatter identified two source files. The candidate uses
  the exact formatted output from the run.
- Flutter 3.50.3 marks the SDK Material import deprecated. The application
  uses the replacement Material UI package. The app lock pins the published
  archive hashes for Material UI 1.14.0, Cupertino UI 1.1.8 and intl 0.20.3,
  and records the existing SDK's Flutter localizations package.
- Chrome timed out on the initial DevTools pipe command before loading the
  Web app. The smoke harness now waits for Chrome's DevTools endpoint and
  uses a loopback WebSocket. A local synthetic transport fixture passed for
  both viewports. Actual browser smoke awaits the next strict run.
- The dependency audit hit invalid input handling before reporting advisory
  results. The Dart build lock includes `_fe_analyzer_shared`, which the
  audit's package-name pattern rejected. The corrected pattern accepts this
  locked package and reports specific validation diagnostics on failure.
  The live audit remains pending.
