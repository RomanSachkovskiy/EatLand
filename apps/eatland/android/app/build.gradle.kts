plugins {
    id("com.android.application")
    id("dev.flutter.flutter-gradle-plugin")
}

android {
    namespace = "eatland.client"
    compileSdk = 36
    buildToolsVersion = "36.0.0"

    defaultConfig {
        applicationId = "eatland.client"
        minSdk = flutter.minSdkVersion
        targetSdk = 36
        versionCode = flutter.versionCode
        versionName = flutter.versionName
    }

    // CI experiment only. Keep the default packaging outside this debug build.
    if (providers.environmentVariable("EATLAND_COMPRESS_JNI").orNull == "true") {
        packaging.jniLibs.useLegacyPackaging = true
    }

    providers.environmentVariable("EATLAND_DEBUG_KEYSTORE").orNull?.let { path ->
        signingConfigs.getByName("debug") {
            storeFile = file(path)
            storeType = "PKCS12"
            storePassword = "android"
            keyAlias = "androiddebugkey"
            keyPassword = "android"
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}

flutter {
    source = "../.."
}

dependencies {
    // SupportSQLiteDatabase is part of the driver API but published as a runtime dependency.
    implementation("androidx.sqlite:sqlite:2.7.0")
    implementation("net.zetetic:sqlcipher-android:4.22.0")
}

// The normal application cannot load an unverified database implementation.
if (providers.gradleProperty("eatlandSqlCipherCandidate").orNull == "true") {
    android.sourceSets.getByName("debug").java.srcDir("src/candidate/java")
    android.sourceSets.getByName("androidTest").java.srcDir("src/candidateTest/java")
    android.defaultConfig.testInstrumentationRunner = "eatland.client.StorageChecks"
} else {
    android.sourceSets.getByName("debug").java.srcDir("src/disabled/java")
}
android.sourceSets.getByName("release").java.srcDir("src/disabled/java")
android.sourceSets.maybeCreate("profile").java.srcDir("src/disabled/java")
