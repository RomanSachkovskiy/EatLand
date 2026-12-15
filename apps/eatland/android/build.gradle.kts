import org.gradle.api.artifacts.dsl.LockMode

allprojects {
    repositories {
        google()
        mavenCentral()
    }
}

val flutterBuildDirectory = rootProject.layout.projectDirectory.dir("../build")
rootProject.layout.buildDirectory.set(flutterBuildDirectory)
subprojects {
    layout.buildDirectory.set(flutterBuildDirectory.dir(name))
    dependencyLocking {
        lockMode.set(LockMode.STRICT)
        lockAllConfigurations()
    }
}

tasks.register<Delete>("clean") {
    delete(rootProject.layout.buildDirectory)
}
