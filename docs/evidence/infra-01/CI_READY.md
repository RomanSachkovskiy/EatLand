# Initial commit check record

Status **READY_FOR_INITIAL_COMMIT — CI_PENDING** applies to the locally checked
initial tree. The first signed push is needed to run Actions. Independent
acceptance requires strict CI and the published signed tree.

| Check | Result | Observation |
| --- | --- | --- |
| Repository and refs | PASS | Public EatLand origin, unborn work, no remote refs, BASE=ROOT |
| Baseline preservation | PASS | All 61 paths retained, checked starting tree 2246de46ce9eb07e2b512ba840408b791f4b4ed4 |
| Approved API package | PASS | All five file digests, exact manifest and allowlisted surface passed |
| Indexed API bytes | PASS | Each staged blob matches its approved on-disk bytes |
| Local regression suite | PASS | 18 tests, including synthetic SSH keys and local-only remotes |
| Tree safety | PASS | Staged public-content scan and indexed whitespace checks |
| Workflow structure | PASS | YAML, read-only permissions, hosted runner, SHA pins and shell syntax |
| OSV client behavior | PASS | Synthetic clear, advisory and incomplete-response cases |
| Existing key and helper bootstrap | PENDING | Same approved fingerprint, owner consent requested for installation and message signing |
| Dependency bootstrap and reviewed locks | CI_PENDING | Separate manual workflow on signed main |
| Real generation, SDK checks and client builds | CI_PENDING | Strict workflow after bootstrap artifacts are reviewed |
| Android runtime | PENDING | Separate from Android debug APK, no device run in this record |
| Dependency audit and third-party notices | CI_PENDING | Live OSV and actual resolved dependency graph pending |
| Commit, push, GitHub Verified, Actions | PENDING | Separate approvals, then verify actual commit SHA and job outcomes |

The historical `RESULTS.md`, `INPUTS.sha256`, `CURRENT.md` and
`CURRENT_INPUTS.sha256` records are kept for their earlier trees.
`CI_INPUTS.sha256` describes this candidate's execution inputs. The owner
report supplies the exact final staged tree SHA and complete file list.

Local verification:

```sh
env -u EATLAND_SIGNING_BUNDLE_V1 python3 -m unittest discover -s scripts/tests -v
env -u EATLAND_SIGNING_BUNDLE_V1 python3 scripts/check_contract.py contracts/1.0.0
env -u EATLAND_SIGNING_BUNDLE_V1 python3 scripts/check_public.py
env -u EATLAND_SIGNING_BUNDLE_V1 git diff --cached --check
sha256sum --check docs/evidence/infra-01/CI_INPUTS.sha256
```

The Flutter release metadata is fetched by the bootstrap workflow for review.
Android's published archive checksums were verified against Google SDK repository
metadata. Strict CI additionally requires the reviewed Android SHA-256 values.
The bootstrap report and artifacts are dependency review inputs, separate from
the strict workflow's build and test evidence.
