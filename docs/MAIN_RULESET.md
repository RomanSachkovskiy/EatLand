# Proposed main ruleset

On 16 December 2026 for published main at
`31a94979cea700722497b72f2a2ddb25ec0f8ad0`, GitHub's repository Rulesets endpoint and effective
rules endpoint for `main` each returned zero rules. The branch endpoint
reported `protected: false`. GitHub supports rulesets for public repositories
on GitHub Free. [GitHub ruleset availability](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/about-rulesets)

The proposed branch ruleset is **EatLand main protection**, with
**Active** enforcement and the sole include target `refs/heads/main`.

| GitHub rule | API type | Expected result |
| --- | --- | --- |
| Require signed commits | `required_signatures` | GitHub must validate commit signatures |
| Require linear history | `required_linear_history` | Reject merge commits |
| Block force pushes | `non_fast_forward` | Reject rewrites of main |
| Restrict deletions | `deletion` | Prevent removal of main |

Leave the bypass list empty. Keep the agreed direct non-force push of a
separately approved, signed commit. Leave mandatory pull requests and
pre-push required status checks outside this proposal. Apply CI after push as
currently configured. The ruleset verifies GitHub-recognized signatures.
The existing CI performs the additional owner-key and identity check. A
workflow changed with the commit still needs an independent review.

After separate owner approval, create the ruleset and verify its name,
target, enforcement and empty bypass list through `GET /repos/{owner}/{repo}/rulesets/{id}`.
Confirm the four effective rules through `GET /repos/{owner}/{repo}/rules/branches/main`
and protected status through the branch endpoint. The next separately approved
signed non-force push can confirm that direct publication still works.
Use read-only configuration checks for deletion and history rewrites.
