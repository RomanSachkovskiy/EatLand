import org.gradle.api.artifacts.dsl.LockMode

plugins {
    kotlin("jvm")
    `java-library`
}

kotlin {
    jvmToolchain(21)
    sourceSets.named("main") {
        kotlin.srcDir(rootProject.file("../../packages/sdk-kotlin/src/main/kotlin"))
    }
}

dependencies {
    api("com.squareup.okhttp3:okhttp:5.4.0")
    implementation(kotlin("reflect"))
    api("com.squareup.moshi:moshi-kotlin:1.15.2")
    implementation("com.squareup.moshi:moshi-adapters:1.15.2")
}

dependencyLocking {
    lockMode.set(LockMode.STRICT)
    lockAllConfigurations()
}
