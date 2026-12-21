# INFRA-01

The owner marked INFRA-01 and INFRA-01.2 **ACCEPTED WITH EXCEPTIONS** at
`ec48ed35e0c23fc77099df43883f26b4fe823c7b`. The signed Git bootstrap,
public transfer, SDKs, Android/Web and Telegram verification and strict
dependency checks passed. The [owner decision](evidence/infra-01.2/OWNER-ACCEPTANCE.md)
records the exact tree, successful CI, temporary debug APK exception and open
independent verification. Earlier evidence remains available in
[final verification](evidence/infra-01/FINAL_VERIFICATION.md).

Android and Web share a Flutter codebase. Telegram is a standalone JVM process.
All clients consume the public API and display server-authoritative results.
Subsequent planning and catalogue work remain on the server.

The permanent [release retention policy](RELEASE_RETENTION.md) sets five
accepted versions per component with protected active, pinned and rollback
builds. It defines the adapter gate before the first release. INFRA-01
provides no permanent release store or deletion automation.
