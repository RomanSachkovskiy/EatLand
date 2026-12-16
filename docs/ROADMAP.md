# Public client roadmap

INFRA-01 establishes Android and Web build infrastructure, the Telegram JVM
process, the public API projection and client SDKs. Product development follows
the separate project roadmap and acceptance gates. The reviewed INFRA-01
baseline has passed strict CI. Independent acceptance remains open. See
[verified evidence](evidence/infra-01/FINAL_VERIFICATION.md).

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
