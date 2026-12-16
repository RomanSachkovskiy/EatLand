# INFRA-01

The reviewed baseline passed the signed Git bootstrap, verified public transfer,
reproducible client SDKs, Android/Web and Telegram verification and strict
dependency checks. See [final verification](evidence/infra-01/FINAL_VERIFICATION.md)
for its exact SHA, TREE and successful CI. Corrections to the documentation
receive a separate CI result once published. Formal acceptance remains an
owner decision.

Android and Web share a Flutter codebase. Telegram is a standalone JVM process.
All clients consume the public API and display server-authoritative results.
Subsequent planning and catalogue work remain on the server.

The permanent [release retention policy](RELEASE_RETENTION.md) sets five
accepted versions per component with protected active, pinned and rollback
builds. It defines the adapter gate before the first release. INFRA-01
provides no permanent release store or deletion automation.
