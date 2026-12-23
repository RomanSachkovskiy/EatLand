# Third-party licences and notices

The project's source licence awaits the owner's choice. Existing third-party
licences apply to their own components.

The [versioned inventory](third-party/DEPENDENCIES.md) identifies the
publisher's licence for the 152 Pub and Maven versions in the reviewed
client, SDK and test dependency set. The hosted Pub licence pages and Maven
POMs were reviewed, including inherited Maven licence metadata. Flutter SDK
libraries such as `flutter`, `flutter_test` and `flutter_localizations` use the
[Flutter SDK licence](https://github.com/flutter/flutter/blob/3.50.3/LICENSE).
The reviewed engine includes [its own licence and third-party notices](https://github.com/flutter/flutter/blob/3.50.3/engine/src/flutter/LICENSE).

The Android APK includes [SQLCipher Android, SQLCipher and LibTomCrypt notices](../apps/eatland/android/app/src/main/assets/licenses/sqlcipher.txt).
AndroidX SQLite is distributed under Apache-2.0.

## Files distributed in this repository

The Android Gradle 9.3.1 and Telegram Gradle 8.14.4 Wrapper scripts and JARs
retain their original Gradle copyright and Apache-2.0 terms. Both JARs carry
the same `META-INF/LICENSE` and neither archive contains a separate NOTICE.
The retained [Apache-2.0 text](third-party/APACHE-2.0.txt) also accompanies
the scripts. Gradle wrapper provenance comes from the
[Android version](https://github.com/gradle/gradle/tree/v9.3.1) and
[Telegram version](https://github.com/gradle/gradle/tree/v8.14.4).

OpenAPI Generator, the Gradle distributions, Temurin and Android SDK tools
are obtained for CI. EatLand does not bundle them as products. Preserve
upstream terms for any future redistribution, including the OpenJDK
Classpath Exception and legal notices if a JDK is ever bundled. The
generator source is [Apache-2.0](https://github.com/OpenAPITools/openapi-generator/blob/v7.28.0/LICENSE).
No SDK package sources, Android APK, Web bundle or Telegram distribution
are attached to the repository.

## Notices required on redistribution

- **BSD-3-Clause and MIT.** Preserve the actual copyright, licence or
  permission notice, conditions and disclaimer for redistributed components.
  Include the BSD binary notices in the materials accompanying the release.
  Do not imply upstream endorsement.
- **Apache-2.0.** Provide the licence text, preserve required attribution and
  any applicable upstream NOTICE, and identify modifications to redistributed
  upstream files where required.
- **EPL-1.0.** JUnit is currently confined to the test classpath. If a
  future payload redistributes it, review and satisfy EPL-1.0 notice and
  source-availability terms for that component before publishing.
- **Flutter engine, Web runtime and fonts.** Preserve the actual notice
  bundle for the engine binaries, Web renderer, embedded fonts and assets
  shipped by the selected build. Check the generated Flutter licence
  assets and copy any additional upstream notices required by the payload.

Before accepting the first production release of each component, inventory
the files actually shipped and attach the matching full licence and NOTICE
texts. Lockfile coverage includes tests and development tooling and cannot
establish which archives or code are present in a particular binary.
Record the reviewed payload digest and check that required notices survive
packaging. Approval of EatLand's source licence is a separate owner decision.
