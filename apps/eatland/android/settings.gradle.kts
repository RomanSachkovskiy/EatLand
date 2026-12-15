pluginManagement {
    val flutterSdk = java.util.Properties().run {
        file("local.properties").inputStream().use(::load)
        requireNotNull(getProperty("flutter.sdk")) { "flutter.sdk must be set" }
    }
    includeBuild("$flutterSdk/packages/flutter_tools/gradle")
    repositories {
        google()
        mavenCentral()
        gradlePluginPortal()
    }
}

plugins {
    id("dev.flutter.flutter-plugin-loader") version "1.0.0"
    id("com.android.application") version "8.13.2" apply false
}

include(":app")
