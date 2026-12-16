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

See [final verification](evidence/infra-01/FINAL_VERIFICATION.md) for the current gate status.
