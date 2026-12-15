# Verified dependency bootstrap artifact

GitHub Actions run `49530151890`, attempt 1, passed on signed commit
`28527ea4e59fb7ab1354b013e2ccc431e42ca25a`. GitHub Verified and tree
`2bcba4fa7a216a9cd2d6305831ddbe9fc06f73df` were confirmed. The outgoing job
validated OpenAPI, generated both SDKs twice, ran Dart code generation, built
Android debug and compiled and tested the Kotlin programs. The strict client
job for that published commit failed its expected missing-lock gate.

Artifact `16873691952` SHA-256:
`d1e287b0534de781eb5531370c18c2c4d718e287baedea6a3808b6b980e1af0e`.
The ZIP contains seven exact dependency files plus provenance and a SHA-256
manifest. All seven payload digests matched, as did their recorded commit,
workflow run and attempt. The lockfiles were imported byte for byte. Pub
dependencies use the public registry or the approved local SDK path. Gradle
metadata pins SHA-256 for 834 Android and 118 JVM artifacts and enables
verification of dependency metadata. The strict runner will exercise these
hashes on freshly resolved public artifacts.

The strict workflow includes the inspected stable Flutter archive digest and
three Android archive digests. These are public pins. The workflow retains
the existing public SSH key variable for Git history verification.

CI with the reviewed locks, Web build and smoke, live OSV audit and runtime
verification remain pending. A debug APK assembled during dependency
bootstrap is evidence of that pass alone.
