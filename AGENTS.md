# EatLand

This public repository owns the Android and Web Flutter shell, Telegram JVM
process, approved public API projection and client SDKs. The server owns
authorization, entitlements, catalogue, planning, optimization and persistence.
Clients use the public API and have no direct access to server databases.
The approved B+ Android exception permits private on-device guest state and
local profile preferences. Server authority and the public contract stay unchanged.
Use only synthetic profiles in automated checks and on disposable emulators.

## Context and checks

- Start with the actual remote, refs, HEAD and `git status`. Read
  `docs/HANDOFF.md`, then open only the documents relevant to the task.
- Keep changes small and preserve staged, unstaged and untracked work. If the
  session is stale, compare the actual remote base and stop on divergent history.
- Run the applicable checks from README. Use synthetic values and temporary
  repositories for negative tests. Record results against the tested inputs.
- Import the exact separately approved public transfer per `docs/API_IMPORT.md`.
  Keep private docs, server code, schemas, identifiers, audits, keys and real
  data outside this repository.

## Git and Personal Signing v2

- Use the existing EatLand `cloud-personal` configuration. Never use the Moon
  Platform key. The only approved identity is
  `RomanSachkovskiy <84938597+RomanSachkovskiy@users.noreply.github.com>`.
- The approved Ed25519 fingerprint is
  `SHA256:cDSJZR6J8LqV4vY0os1NxYXxaC8BMnF25fuxN+cS9JQ`.
- Use the reviewed Git helper installed outside the checkout. Verify the base
  against remote main and the staged tree against the owner-approved TREE.
  Submit BASE, TREE, title and check results for separate commit approval.
- For an empty history, require an empty remote, no local commits and BASE=ROOT.
  Verify the signed root has no parent. Subsequent commits must have one parent
  equal to BASE. Report the verified TIP and wait for separate push approval.
- Push only the approved TIP to EatLand main after verifying remote BASE again.
  Commit and push are explicit actions. Force push, automatic publication,
  destructive resets and unauthorized history operations are forbidden.
- Normal trusted commands run with `env -u EATLAND_SIGNING_BUNDLE_V1`. Trusted local
  builds, SDK setup and audits use [developer preflight](docs/DEV_ENVIRONMENT.md)
  only on machines provisioned without signing bindings. Keep untrusted PRs
  and independent final checks on unsigned GitHub-hosted runners.
  The bundle remains accessible to processes with access to the original
  environment or memory. Keep it out of arguments, logs, artifacts and CI.

## Release storage

- Retain at most five successful, accepted versions **per component**.
  Android, Web and Telegram have independent limits. Active, pinned and
  required rollback versions count towards the limit and are protected.
- Before accepting a sixth, choose the oldest safe, unprotected build of that
  component by successful completion time and stable ID. Block acceptance if
  no safe candidate exists. Keep temporary and failed builds outside the
  accepted set. Protect unknown artifacts, other components, Git history and
  audit and CI evidence from deletion.
- Apply the provenance, protection, serialization, atomic registry and
  recovery rules in `docs/RELEASE_RETENTION.md`. Pass the first-release gate
  for the concrete adapter and obtain separate owner authorization before
  enabling deletion.

## CI performance

Target 90 seconds from workflow creation through every required check on the
current SHA, including Android runtime and live OSV. Rerun checks each time.
Prefer independent jobs, verified input caching and removal of duplicate work.
Preserve coverage, quality, security and reproducibility. Measure cold and warm
latency, critical path and runner-minutes for infrastructure changes. Explain
growth, investigate safe optimizations and report material regressions to the
owner. See [CI performance](docs/CI_PERFORMANCE.md).

## CI products

Keep successful run downloads to usable products and one compact seven-day
evidence archive. Verify the exact universal debug APK on x86_64. Measure
raw APK bytes against 70,000,000 and obtain an owner decision on deviations.
The [owner's temporary exception](docs/evidence/infra-01.2/OWNER-ACCEPTANCE.md)
permits up to 85,000,000 bytes for the universal debug APK with all three
ABIs until Android optimization starts or the first release, whichever is
earlier. For universal debug APKs containing SQLCipher, the owner approved a separate
90,000,000-byte ceiling with all three ABIs. The full CI gate remains mandatory.
Report APK mode, ABIs, Web and JVM payload bytes, ZIP sizes, hashes, speed
and failures. Flag growth against comparable builds and investigate it.
Web, JVM and cache sizes have no fixed budget. Count only complete green
runs as verified. Never grant cleanup rights to build code or PRs.
