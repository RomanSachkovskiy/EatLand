# Public API import

The only API source is the server's owner-approved public projection. Obtain the
five original files from the owner after separate approval. The approved transfer
may be staged in a local directory outside the repository. Avoid any tools that
rewrite the bytes.

```sh
python3 scripts/check_contract.py --archive /path/to/approved.zip
python3 scripts/check_contract.py --archive /path/to/approved.zip --import-to contracts/1.0.0
python3 scripts/check_contract.py contracts/1.0.0
```

The package contains `openapi.json`, `manifest.json`, `README.md`,
`auth-providers.json` and `planning-job.json`. The external trust record lives
in the validator and must be approved independently of the files it verifies.
The manifest is checked against its pinned SHA-256. The file set is checked
again against the individually pinned SHA-256 values. Verify the manifest version, generator pin and exact file map against the independent trust record.

Allowed OpenAPI 3.0.3 operations for version 1.0.0:

- `GET /api/v1/auth/providers`
- `GET /api/v1/me`
- `GET /api/v1/products/eatland/planning-jobs/{id}`

The validator rejects extra routes and methods, unresolved and external
references, unreachable components, and unapproved URLs and security schemes.
The JAR performs OpenAPI schema validation before generation. Review parameters,
metadata and the complete referenced model set against the actual transfer.
Update the pinned policy only as part of separate owner approval.

GitHub Actions runs one build-time generation path. It produces Dart `dart-dio` and Kotlin
`kotlin/jvm-okhttp4` SDKs, with a second run for deterministic comparison.
The generated directories are excluded from Git. Keep generation settings and
dependency locks in version control once validated. Use handwritten adapters
outside the generated output. The SDKs are for local client use.
