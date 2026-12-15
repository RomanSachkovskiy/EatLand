# Security

The server is authoritative for authorization, prices, limits, availability,
budgets, results and revisions. The clients use the approved public API.
Client state must never grant Premium or change an authoritative server decision.
The client adapters must enforce bounded timeouts, an explicit HTTPS origin and
no credential forwarding on redirects. Keep tokens out of logs, URLs and
frontend compilation settings.

## Personal Signing v2

Only EatLand's existing key is authorized. Use `cloud-personal` and the
identity and exact fingerprint recorded in AGENTS.md. Install the reviewed
helper independently of the checkout:

```sh
env -u EATLAND_SIGNING_BUNDLE_V1 scripts/bootstrap-signing <reviewed-sha256>
export PATH="$HOME/.local/share/eatland-git:$PATH"
env -u EATLAND_SIGNING_BUNDLE_V1 git eatland init
env -u EATLAND_SIGNING_BUNDLE_V1 git eatland base
```

Obtain the expected bootstrap digest through the owner review of the trusted
source. Reinstall after verifying that digest in a new task. Use `git eatland
check` for a separately authorized test message. The installed helper unwraps
the encrypted OpenSSH key only for signing. It loads a short-lived agent, checks
the computed key and fingerprint, and destroys the agent on normal exit or a
handled signal. The passphrase moves over a private pipe. The original bundle
is secret because it contains both the encrypted key and its passphrase.

Use `git eatland commit --base BASE --tree TREE --title TITLE` only with specific
commit approval. The root base marker is `ROOT`. Collect the resulting TIP and
verify the signed object. Following separate push approval, use
`env -u EATLAND_SIGNING_BUNDLE_V1 git eatland push --base BASE --tree TREE
--tip TIP --title TITLE`. If the remote base or the approved inputs changed,
stop and obtain approval for the new set. Chat approval is a procedural control.

The Vault binding makes key material available between tasks. Removing the
bundle from one command's environment reduces accidental exposure. Same-task
processes that can access the originating environment or memory remain a risk.
Run external build tools and untrusted PR code on bundle-free GitHub-hosted runners. Keep access
restricted in signing tasks. Stronger isolation and one-time approvals are
required before P17.

## Public repository

Review the complete staged diff, run the indexed content scanner, verify the
contract independently and inspect resolved dependency graphs. The scanner can
detect specified patterns and disallowed paths. Manual review remains necessary
for project-specific private content.

Proposed main ruleset for owner approval: signed commits, linear history, block
force pushes, and restrict deletions. Preserve the authorized direct push flow.
CI should receive the independently reviewed public key through
`EATLAND_SIGNING_PUBKEY`. A workflow from the commit under validation can be
changed by that commit. Independent enforcement requires repository controls or
a trusted external verification workflow. External PRs have read-only CI and
can use contributor identities.
