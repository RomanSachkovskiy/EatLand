# Hosted bootstrap compatibility

The published initial commit `bddd5a9316b8c181a48307a8032132ee06ff84ad`
was signed and GitHub Verified. Strict CI attempt 2 passed the public tree,
18 regression tests, the owner SSH signature and the approved contract.
The client job stopped at the expected missing-lock guard.

- Inspect run `49528676188` passed. Its ZIP matched the GitHub artifact
  SHA-256 `c0ad58a0acf984557dd540ac9748c0dff287c4f3b63f52ac0cb12e1a3c115a38`.
- The official Linux Flutter 3.50.3 / Dart 3.14.3 stable record pinned SHA-256
  `2e33e549e2dc61593bad95296ca55da2bae072c2d84e9c010d80a982037364ce`.
- Resolve run `49528802831` passed owner and public-input checks, and installed
  the checked Flutter, Java, generator and Android packages. Lock resolution
  then failed when Flutter rejected Android Gradle 8.14.4. The artifact step
  was skipped.
- Flutter 3.50.3 enforces Gradle 9.3.1 and AGP 9.1.1 as minimums. Its
  compatibility table pairs AGP 9.1.x with Gradle 9.3.1 or later. The local
  fix uses these minimum versions for Android and retains Telegram's
  Gradle 8.14.4. Google Maven publishes AGP 9.1.1.
- The Android Wrapper JAR and ZIP are pinned to Gradle's published SHA-256
  values. The successor must be separately signed and pushed. The corrected
  bootstrap, generated lockfiles, strict builds and acceptance remain pending.

Sources are the Flutter 3.50.3 tag, Google Maven and the official Gradle
distribution checksum sidecars. The two retained historical evidence files
for initial CI describe the prior tree.
