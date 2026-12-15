# INFRA-01 verification record

Status **PARTIAL**. The first implementation pass uses synthetic contract and
key fixtures. The real transfer, clean toolchain setup and signed publication
remain pending.

| Check | Result | Observation |
| --- | --- | --- |
| Repository identity and visibility | PASS | Public `RomanSachkovskiy/EatLand`, owner confirmed |
| Remote refs before work | PASS | Git exit 0 with empty output, GitHub API reported an empty repository |
| Local prerequisite check | PASS | Unborn `work`, clean starting checkout |
| Signing variable presence | PASS | Four bindings present, bundle value undisclosed |
| Public signing fingerprint | PASS | Exact match to AGENTS.md |
| Bootstrap in temporary HOME | PASS | Reviewed SHA accepted, wrong SHA rejected, installed file unchanged |
| Indexed public tree | PASS | 47 candidate files passed scanner and staged whitespace check in an isolated repository |
| Synthetic signing | PASS | Root and successor, local non-force push, agent cleanup, altered data, wrong key and stale inputs |
| Synthetic import and public scan cases | PASS | Path and method allowlist, closed schema, internal URL, references, digest substitution and blocked files |
| Actual transfer and manifest | BLOCKED | Approved five original files pending |
| Setup and tool versions | PARTIAL | Git 2.56.1, Python 3.12.14 and Debian JDK 21.0.13 observed. Official Flutter source points to stable Dart 3.14.3. |
| Flutter lock/analyze/test and builds | BLOCKED | Clean Flutter setup and lock resolution pending |
| Android runtime | BLOCKED | Debug APK build and runtime environment unverified |
| Web runtime | BLOCKED | Web build and browser smoke unverified |
| Gradle/Kotlin build and Telegram check | BLOCKED | Clean dependency resolution, verification metadata and runtime checks pending |
| SDK generation, compilation and contract fixtures | BLOCKED | Approved package pending |
| Dependency graph, audit and notices | BLOCKED | Actual resolution and audit inputs pending |
| Real signing check | BLOCKED | Separate test message approval pending |
| Signed commit, push, GitHub Verified, Actions | BLOCKED | Separate confirmations and verified tree pending |

Reproduce the synthetic run in a bundle-free environment with usable Unix
sockets:

```sh
python3 -m unittest discover -s scripts/tests -v
python3 scripts/check_public.py
git diff --cached --check
```

The first command passed 15 tests, including signature verification and push
against temporary local fixtures. The active command sandbox denied Unix socket
binding. The same test suite passed outside that sandbox with the actual bundle
removed from the test process and no remote GitHub destinations.

Official GitHub, Maven, Google Maven and Gradle endpoint checks succeeded for the
pinned tool references. Flutter storage access through the active policy was
denied. Official Temurin and Gradle SHA-256 sidecars were read, and both Wrapper
JARs match the pinned official digest. The generator digest will be verified
against the JAR before execution.

Expected public OpenAPI SHA-256:
`8939c446e7f242fa866eb316cd5212970f828cc387b765c0eec4f95ee0e51327`.
Expected public transfer manifest SHA-256:
`c42777e1656356a5d2e8bacf6da3d7b1aa18f2698feb8c53fcfdaeca1c9945f9`.
These values are approval inputs. Actual file hashes remain pending.

`INPUTS.sha256` binds source, tooling and configuration inputs used for this
partial verification. The final owner report will bind an accepted evidence
record to the approved Git tree. Evidence documents are outside that input
manifest to avoid self-reference.
