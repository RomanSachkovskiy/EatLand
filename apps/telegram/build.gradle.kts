import org.gradle.api.artifacts.dsl.LockMode

plugins {
    kotlin("jvm") version "2.4.21"
    application
}

kotlin {
    jvmToolchain(21)
}

application {
    mainClass.set("eatland.telegram.MainKt")
}

dependencies {
    implementation(project(":sdk"))
    testImplementation(kotlin("test"))
}

tasks.test {
    systemProperty("eatland.contract.fixtures", rootProject.file("../../contracts/1.0.0").absolutePath)
}

dependencyLocking {
    lockMode.set(LockMode.STRICT)
    lockAllConfigurations()
}
