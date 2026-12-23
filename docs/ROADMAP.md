# Public client roadmap

| Milestone | Status | Scope |
|---|---|---|
| INFRA-01 and INFRA-01.2 | **ACCEPTED WITH EXCEPTIONS** | Signed Android, Web and Telegram infrastructure, approved public API, SDKs and reproducible CI. [Owner decision](evidence/infra-01.2/OWNER-ACCEPTANCE.md) |
| INFRA-01.3 | NOT_STARTED | Separate Android size and CI optimization milestone with targets of 70,000,000 APK bytes and 90 seconds for the complete CI. [Measurement plan](CI_PERFORMANCE.md) |
| Android Offline First B+ | APPROVED | [Architecture and boundaries](ANDROID_OFFLINE_FIRST_PLAN.md) |
| O1.1 Android offline core | IN_PROGRESS | Guest shell and profile sources added. Encrypted persistence and runtime acceptance pending. |

Independent Android ZIP and CanvasKit verification remains open. P08 has not
started. Central project scope and stage ordering remain in the project roadmap.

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
