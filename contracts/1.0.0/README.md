# EatLand API contract 1.0.0

This package supports Flutter Android and Web and a separately deployable Kotlin/JVM Telegram bot. iOS and desktop clients can use the same contract later. Clients and the bot reach product data through the API. They have no PostgreSQL connection. Planning, optimization, entitlement decisions, independent validation, budgeting and permitted-fact verification run on the server.

Use the configured HTTPS API base URL. Read provider availability before offering sign-in. Treat unrecognized provider and availability codes as unavailable. Send the session bearer token only to the configured API origin on authenticated calls and exclude it from logs. Handle 401 as a session failure and 404 as an unavailable resource. Treat planning-job responses as status metadata and show a neutral fallback for future state codes. Preserve ETag as opaque metadata. The contract exposes three GET operations and supports a read-only integration.

## Import and generate

1. Import only the files in the owner's approved package. Compare the SHA-256 of `manifest.json` with the digest provided separately by the owner. Verify every file against the manifest and check that `contractVersion` agrees with `info.version` in `openapi.json`. Preserve the exact bytes in Git.
2. On JDK 21, obtain the OpenAPI Generator CLI JAR at the Maven Central coordinate `org.openapitools:openapi-generator-cli:7.28.0`. Verify its SHA-256 from the manifest before running it. Run the following in a clean checkout with `OPENAPI_GENERATOR_JAR` set to the verified JAR's path.

   ```sh
   java -jar "$OPENAPI_GENERATOR_JAR" validate -i openapi.json
   java -jar "$OPENAPI_GENERATOR_JAR" generate -i openapi.json \
     -g kotlin --library jvm-okhttp4 --additional-properties=packageName=eatland.sdk \
     -o build/sdk/kotlin
   java -jar "$OPENAPI_GENERATOR_JAR" generate -i openapi.json \
     -g dart-dio --additional-properties=pubName=eatland_sdk -o build/sdk/dart
   ```

3. In EatLand CI, repeat verification and generation from the checked-in package. Use locked dependencies, compile Kotlin, run Dart code generation and analysis, and exercise both SDKs with `auth-providers.json` and `planning-job.json`. Verify decoding of an unknown provider and availability, a nullable reason and the job revision. Check the client handles an unknown job state. Fail on digest or generation drift. Public CI uses only public dependencies and EatLand checkout contents. It must have no access credentials for private repositories.
