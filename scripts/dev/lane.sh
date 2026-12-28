#!/usr/bin/env bash
set -euo pipefail
[[ ${EATLAND_BOUND:?} == no && -z ${EATLAND_SIGNING_BUNDLE_V1+x}${MOON_SIGNING_BUNDLE_V1+x} ]]
root=$PWD
graphs=$OUT/dependency-evidence
ci=$root/scripts/ci
app=$root/apps/eatland
gradle=(--no-daemon --no-build-cache --max-workers=4 --dependency-verification strict -I "$ci/dependencies.init.gradle")
pub=(--enforce-lockfile)
if [[ $PROFILE == offline ]]; then
  gradle+=(--offline)
  pub+=(--offline)
fi
case $1 in
  configure)
    flutter config --no-analytics --jdk-dir "$JAVA_HOME" --android-sdk "$ANDROID_HOME"
    flutter --version --machine | python3 -c 'import json,sys; v=json.load(sys.stdin); sys.exit((v["frameworkVersion"], v["dartSdkVersion"], v["channel"]) != ("3.50.3","3.14.3","stable"))'
    ;;
  generate)
    java -version 2>&1 | grep -E 'Temurin-21\.0\.13\.1\+2|build 21\.0\.13\.1\+2'
    scripts/generate-sdks
    ;;
  sdk)
    cp scripts/locks/sdk-dart.pubspec.lock packages/sdk-dart/pubspec.lock
    cd packages/sdk-dart
    dart pub get "${pub[@]}"
    dart run build_runner build
    dart analyze
    dart pub deps --json > "$graphs/dart-sdk-dependencies.json"
    ;;
  dependencies)
    cd "$app"
    flutter pub get "${pub[@]}"
    flutter pub deps --json > "$graphs/flutter-dependencies.json"
    python3 "$root/scripts/check_dependency_graph.py" "$graphs/"*-dependencies.json
    ;;
  tests)
    cd "$app"
    dart format --output=none --set-exit-if-changed lib test
    flutter analyze --no-pub
    flutter test --no-pub
    ;;
  web)
    (cd "$app" && flutter build web --no-pub --no-web-resources-cdn)
    node scripts/web-smoke.mjs
    python3 scripts/dev/product.py web "$app/build/web"
    ;;
  telegram)
    (cd apps/telegram && ./gradlew --no-daemon --version) | grep -Fx 'Gradle 8.14.4'
    export EATLAND_GRAPH_OUTPUT="$graphs/telegram-dependencies.json"
    (cd apps/telegram && python3 "$ci/resolve.py" ./gradlew "${gradle[@]}" --console=plain \
      :sdk:check check build installDist run --args=--check eatlandResolvedDependencies)
    dist=apps/telegram/build/install/eatland-telegram
    "$dist/bin/eatland-telegram" --check
    python3 scripts/dev/product.py telegram "$dist"
    ;;
  android)
    (cd apps/eatland/android && ./gradlew --no-daemon --version) | grep -Fx 'Gradle 9.3.1'
    grep -Eq '^Pkg.Revision *= *28\.2\.13676358[[:space:]]*$' "$ANDROID_HOME/ndk/28.2.13676358/source.properties"
    grep -Eq '^Pkg.Revision *= *2[[:space:]]*$' "$ANDROID_HOME/platforms/android-36/source.properties"
    grep -Eq '^Pkg.Revision *= *36\.0\.0[[:space:]]*$' "$ANDROID_HOME/build-tools/36.0.0/source.properties"
    keytool -genkeypair -keystore "$EATLAND_DEBUG_KEYSTORE" -storetype PKCS12 \
      -storepass android -keypass android -alias androiddebugkey \
      -dname 'CN=Android Debug,O=Android,C=US' -keyalg RSA -keysize 2048 -validity 30
    export EATLAND_GRAPH_OUTPUT="$graphs/android-dependencies.json"
    (cd "$app" && flutter build apk --debug --config-only --no-pub)
    (cd "$app/android" && ./gradlew "${gradle[@]}" \
      -Ptarget-platform=android-arm,android-arm64,android-x64 -Ptarget=lib/main.dart \
      :app:assembleDebug :app:assembleDebugAndroidTest eatlandResolvedDependencies)
    apk="$app/build/app/outputs/apk/debug/app-debug.apk"
    python3 "$ci/products.py" apk "$apk" --require-compressed
    python3 scripts/dev/native.py "$apk" > "$OUT/android/native.json"
    cp "$apk" "$OUT/android/"
    ;;
  split)
    (cd "$app" && flutter build apk --debug --no-pub --split-per-abi)
    for abi in armeabi-v7a arm64-v8a x86_64; do
      apk="$app/build/app/outputs/flutter-apk/app-$abi-debug.apk"
      python3 "$ci/products.py" apk "$apk" "$abi" --require-compressed
      python3 scripts/dev/native.py "$apk" "$abi" > "$OUT/android/$abi.json"
      cp "$apk" "$OUT/android/"
    done
    ;;
  runtime)
    timeout 15 emulator -accel-check | grep -Fx 0
    timeout 900 bash scripts/common/storage.sh
    cp "$RUNNER_TEMP"/{storage-result,boot-seconds} "$OUT/runtime-evidence/"
    ;;
  graph)
    python3 scripts/dev/inventory.py "$graphs"
    python3 scripts/check_dependency_graph.py "$graphs/"*-dependencies.json
    ;;
  audit)
    python3 "$ci/audit-dependencies.py" \
      --pub "$graphs/flutter-dependencies.json" --pub "$graphs/dart-sdk-dependencies.json" \
      --maven "$graphs/android-dependencies.json" --maven "$graphs/telegram-dependencies.json" \
      --inventory docs/third-party/DEPENDENCIES.md --evidence "$graphs/osv.json"
    ;;
  *) exit 2 ;;
esac
