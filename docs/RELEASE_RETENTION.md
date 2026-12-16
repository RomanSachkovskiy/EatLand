# Release build retention

## Accepted versions

The permanent registry may retain at most five successful, explicitly accepted
release builds for each component independently.

| Component | Limit |
| --- | ---: |
| Android | 5 |
| Web | 5 |
| Telegram | 5 |

Active and pinned builds and the required rollback build count towards the
limit. Protect all of them from deletion. Count a build only after its release
acceptance, successful completion and provenance have been verified.
Failed, unconfirmed and temporary CI builds stay outside this registry.
The dependency bootstrap keeps its separate seven-day GitHub Actions expiry.

Before accepting a sixth build, automatically select the oldest safe,
unprotected build of the same component. Order candidates by successful
completion time in UTC, then by immutable stable build ID in ascending order.
If no safe candidate exists, block acceptance. Verify the digest and origin
of the incoming build and the candidate. Treat absent protection, identity,
digest or provenance data as an unsafe state. Never delete an artifact of
unknown origin, a protected build, another component's build, Git history,
audit evidence or GitHub Actions history.

## Storage adapter contract

No permanent release storage adapter is configured in INFRA-01. Apply these
requirements when configuring one:

1. Verify the incoming immutable artifact, its digest, component, successful
   completion and explicit acceptance authority. Stage it outside the
   accepted set until the registry operation succeeds.
2. Serialize acceptance, protection changes and cleanup for the component.
   Under the same lock or conditional transaction, reread protection state
   and select a candidate. Record the operation with a stable idempotency key.
3. Atomically update the durable registry to accept the incoming build and
   retire the selected entry as one transaction. If no candidate is needed,
   record only the acceptance. Keep the durable cleanup intent with the
   registry update. The accepted set stays within the limit.
4. Before physical deletion, confirm the recorded candidate still matches
   the immutable stored object and digest, belongs to the component, and
   remains retired, unreferenced and unprotected. Serialize that check with
   protection updates and deletion. Leave the object intact on any ambiguity.
5. On retry or restart, read the durable operation and resume idempotently.
   Discard an uncommitted acceptance or resume its recorded cleanup. Hold
   further acceptance for that component while a conflicting or uncertain
   operation needs reconciliation. Keep the recovery and audit record.

## First-release gate

Before the first release for any component, obtain separate approval for its
concrete storage adapter and deletion behavior. Demonstrate the first five
acceptances, the deterministic sixth-build replacement, ties on completion
time, refusal when all five are protected, mismatched digest or provenance,
separate component limits, concurrent protection updates, and recovery after
an interruption before and after the registry update. Test on disposable
fixtures. Production deletion remains disabled until this gate passes and
the owner separately authorizes it. Ordinary CI remains verification work.
