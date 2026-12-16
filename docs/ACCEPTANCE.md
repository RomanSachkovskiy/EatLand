# Independent acceptance

1. Confirm EatLand ownership, public visibility, initial or current remote main,
   and separate commit and push approval for the reported BASE/TREE/TIP.
2. Run the independent contract verifier and compare the file digests against the
   owner-approved transfer records.
3. Rebuild the SDKs and verify deterministic output, compilation and contract
   tests. Exercise unknown API values, error responses, ETags, nullable fields
   and the synthetic decimal precision case.
4. Verify Android debug APK, Web build and browser smoke, Telegram test and
   check-mode launch. Record Android runtime separately.
5. Verify the indexed tree, dependencies, licenses, supply-chain pins and
   negative scenarios. Record precise reasons for any blocked check.
6. Confirm the published tree, GitHub Verified and completed CI runs. Compare
   the evidence input manifest to the final executable inputs.
7. Record independent findings and obtain the owner's acceptance decision.

## INFRA-01.1

Check the [equivalence matrix and benchmarks](CI_PERFORMANCE.md) against
the signed SHA. Verify SHA-256 for each downloaded artifact ZIP against the
Actions API and check the nested evidence manifests. Confirm the same APK
digest in producer and runtime. Reconcile all four resolved graphs with
the inventory and OSV response count. Review negative tests and actual
device assertions, the exact cache keys, hit/miss and integrity logs, and
the status of each required job. Keep failures in the sample log. Compare
fresh cold and warmed dispatches and explain differences in runner image,
queue and elapsed time. Report any material regressions before acceptance.
