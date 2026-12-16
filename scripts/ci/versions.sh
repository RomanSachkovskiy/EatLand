#!/bin/sh
set -eu
flutter config --no-analytics --jdk-dir "$JAVA_HOME" --android-sdk "$ANDROID_HOME"
flutter --version --machine | python3 -c 'import json,sys; v=json.load(sys.stdin); assert (v["frameworkVersion"], v["dartSdkVersion"], v["channel"]) == ("3.50.3", "3.14.3", "stable"), v; print("Flutter 3.50.3 / Dart 3.14.3 stable")'
dart --version
java -version 2>&1 | tee "$RUNNER_TEMP/eatland-java-version.txt"
grep -Eq 'Temurin-21\.0\.13\.1\+2|build 21\.0\.13\.1\+2' "$RUNNER_TEMP/eatland-java-version.txt"
sdkmanager --version
grep -Ex 'Pkg.Revision[[:space:]]*=[[:space:]]*2' "$ANDROID_HOME/platforms/android-36/source.properties"
grep -Ex 'Pkg.Revision[[:space:]]*=[[:space:]]*36\.0\.0' "$ANDROID_HOME/build-tools/36.0.0/source.properties"
(cd apps/eatland/android && ./gradlew --no-daemon --version) |
  tee "$RUNNER_TEMP/eatland-android-gradle-version.txt"
grep -Fx 'Gradle 9.3.1' "$RUNNER_TEMP/eatland-android-gradle-version.txt"
if [ "${GITHUB_JOB:-}" != android ]; then
(cd apps/telegram && ./gradlew --no-daemon --version) |
  tee "$RUNNER_TEMP/eatland-telegram-gradle-version.txt"
grep -Fx 'Gradle 8.14.4' "$RUNNER_TEMP/eatland-telegram-gradle-version.txt"
fi
flutter doctor -v
