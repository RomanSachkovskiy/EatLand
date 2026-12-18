# Public client roadmap

INFRA-01 establishes Android and Web build infrastructure, the Telegram JVM
process, the public API projection and client SDKs. Product development follows
the separate project roadmap and acceptance gates. The reviewed INFRA-01 baseline passed strict CI and Android runtime.
Formal acceptance belongs to the owner. INFRA-01.2 is testing CI reliability,
90-second completion, a universal debug APK up to 70,000,000 bytes and
usable Web and JVM downloads. Local review corrections cover CI evidence, native
APK inspection, transport and product checks. The second audit corrections add
verified Android teardown, shared product validation and ELF load segment checks.
Hosted checks are pending. P08 has not started. [Measurement plan](CI_PERFORMANCE.md)

Retain these client design directions for the product work:

- Green primary interface and a warmer yellow-toned background. The refrigerator
  area uses turquoise. Exact colours are pending design approval.
- A horizontal week and vertical meal cards for the selected day.
- Separate menu-first and basket-first entries with a unified server result and
  server revision.
- Responsive Web and complete Telegram flows for supported Free features inside
  the chat, with Web transitions only where the flow needs them.

Detailed product design and production releases have separate milestones.

Before the first release, each component must pass the
[storage adapter gate](RELEASE_RETENTION.md) and the
[third-party notice review](THIRD_PARTY_NOTICES.md) for its release payload.
