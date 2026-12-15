# INFRA-01

Complete this infrastructure milestone with a signed Git bootstrap, a verified
transfer, reproducible client SDKs, Android/Web and Telegram verification,
supply-chain checks, and owner-approved publication. The first signed push enables the GitHub Actions
dependency bootstrap. The first commit can be approved with CI pending. Only
the reviewed strict workflow can supply build and audit evidence. Acceptance is independent
and follows publication and successful CI.

The Android and Web applications share a Flutter codebase. Telegram is a
standalone JVM process. All clients consume the public API and display
server-authoritative results. Keep the public client roadmap focused on this
repository. Subsequent planning and catalogue work remain on the server.

Accepted release storage is limited to five successful versions per component:
Android, Web and Telegram. Active, pinned and rollback versions are protected.
If all five are protected, block new publication. CI directories and verification
builds are temporary. Each storage adapter needs its own review before the
first release.
