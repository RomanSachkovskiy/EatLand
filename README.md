# EatLand

EatLand contains the public client infrastructure for Flutter Android and Web
and a separate Telegram JVM process. The server owns the catalogue, planning,
authorization and entitlements. Android also supports an offline guest shell.
Android saves guest profiles with SQLCipher and Android Keystore. See the
[offline core handoff](docs/HANDOFF.md) before testing it.

## Android O1.2 · 0.1.2+2

Open the guest profile without a server. From the drawer, open Продукты,
Рецепты or Холодильник. Create a product in the ingredient selector, add
steps and lots, then filter recipes by availability. A recipe preview never
consumes inventory. The local catalogue starts empty. An unknown expiry
does not qualify for strict matching.

See the [local schema and arithmetic](docs/O12.md) and
[offline roadmap](docs/ANDROID_OFFLINE_FIRST_PLAN.md).
Only the Android guest scope has these features. Web, Telegram and the
public API remain independent. Debug builds from different attempts can
have different signing certificates. Use a disposable device for tests.

## Status

The approved OpenAPI 1.0.0 transfer is imported. Flutter uses the generated
SDK for the public provider-availability probe. Telegram has a generated-SDK
adapter and an offline configuration check.

The reviewed baseline passed strict CI for both SDKs, Flutter, Android debug
APK, Web and Chromium smoke, Telegram and the dependency audit. Android
runtime passed on the API 36 emulator. See the [baseline and combined CI
procedure](docs/CI_PERFORMANCE.md) and
[handoff](docs/HANDOFF.md). Independent acceptance remains an owner decision.

## Checks and builds

For trusted development without signing credentials see the
[setup and preflight guide](docs/DEV_ENVIRONMENT.md). Run
`./scripts/dev/preflight.sh quick` while editing and
`./scripts/dev/preflight.sh full` before proposing a tree.

Run the public-tree and contract checks in the trusted signing workspace:

```sh
env -u EATLAND_SIGNING_BUNDLE_V1 python3 -m unittest discover -s scripts/tests -v
env -u EATLAND_SIGNING_BUNDLE_V1 python3 scripts/check_contract.py contracts/1.0.0
env -u EATLAND_SIGNING_BUNDLE_V1 python3 scripts/check_public.py
env -u EATLAND_SIGNING_BUNDLE_V1 git diff --cached --check
```

GitHub Actions runs the pinned setup, SDK generation, Flutter Android and Web
builds, Telegram build, browser smoke and dependency audit. Follow
[development](docs/DEVELOPMENT.md) for initial lock bootstrap and the strict
workflow. Follow [API import](docs/API_IMPORT.md) for a separately approved
contract update.

Set `EATLAND_API_ORIGIN` to an HTTPS origin for configuration only. For Flutter
pass it with `--dart-define=EATLAND_API_ORIGIN=https://api.example.test`.
For Telegram pass it as an environment variable. Frontend configuration is public.
The synthetic Flutter client is injected by tests. Telegram check mode requires
no bot token.

Git signing uses the independently reviewed helper and separate owner approvals
for each commit and push. See [security](docs/SECURITY.md). The project licence
is pending an owner decision. Public visibility alone grants no project licence.

## Release retention

Android, Web and Telegram each have a separate limit of five accepted
successful release builds. Active, pinned and required rollback builds count
towards that limit. The [release storage policy](docs/RELEASE_RETENTION.md)
defines how the first storage adapter must enforce it. See
[third-party notices](docs/THIRD_PARTY_NOTICES.md) for licence and
redistribution requirements.
