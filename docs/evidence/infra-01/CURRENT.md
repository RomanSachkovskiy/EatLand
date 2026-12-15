# Verification after the approved API import

Status **PARTIAL**. The baseline report and manifest remain at
`RESULTS.md` and `INPUTS.sha256`. Those files record the earlier checkout.

| Check | Result | Observation |
| --- | --- | --- |
| Repository and refs | PASS | Confirmed EatLand origin, unborn work and empty remote |
| ZIP digest and shape | PASS | Owner-pinned SHA-256 and exactly five unencrypted ordinary entries |
| Manifest and file digests | PASS | Version, generator pin, exact map, and imported bytes match independent pins |
| Actual OpenAPI structural policy | PASS | Three GET operations, UUID parameter, five models, one bearer scheme and ETag |
| Python regression suite | PASS | 18 tests, including the previous 15 |
| Indexed public content and whitespace | PASS | Isolated candidate index, full content scanner and staged diff check |
| Shell, browser smoke driver syntax | PASS | `sh -n` on entry points and `node --check scripts/web-smoke.mjs` |
| Pinned CLI OpenAPI schema and repeated generation | BLOCKED | Verified generator execution requires the clean build task |
| SDK and app compilation, lockfiles, runtime graph audit | BLOCKED | Clean Flutter/JVM toolchain environment and first resolution pending |
| Android APK and runtime | BLOCKED | Actual debug build and device check pending as separate steps |
| Web build and smoke | BLOCKED | Chrome smoke driver written, actual static build and browser run pending |
| Telegram startup and SDK fixture suites | BLOCKED | Actual Gradle and Flutter suites pending |
| Real signing check | BLOCKED | Separate test message approval pending |
| Commit, GitHub Verified, Actions | BLOCKED | Ready tree and separately scoped owner approvals pending |

Reproduce the verified local checks from the repository root:

```sh
python3 scripts/check_contract.py --archive /path/to/owner-approved.zip
python3 scripts/check_contract.py contracts/1.0.0
python3 -m unittest discover -s scripts/tests -v
git diff --cached --check
python3 scripts/check_public.py
sha256sum -c docs/evidence/infra-01/CURRENT_INPUTS.sha256
```

The test process had no personal bundle and the SSH/Git cases used temporary
synthetic keys and repositories. The active sandbox requires permission for the
local SSH-agent socket. The real key was not used for this run.

- Archive SHA-256:
  `1d07d30e5e690333d006d5011fd14898c8dcf22ac0252e176ec7999f808bf33a`.
- OpenAPI SHA-256:
  `8939c446e7f242fa866eb316cd5212970f828cc387b765c0eec4f95ee0e51327`.
- Manifest SHA-256:
  `c42777e1656356a5d2e8bacf6da3d7b1aa18f2698feb8c53fcfdaeca1c9945f9`.

The active Cloud task still has the personal signing bundle binding and denies
official Flutter storage. Its JDK is Debian OpenJDK 21.0.13; Flutter, standalone
Dart, Gradle and Android SDK Manager are absent from PATH. The separate build
task is an acceptance prerequisite. See the development guide for owner setup.
