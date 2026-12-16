# Main ruleset

GitHub API confirmed Ruleset 29729438, **EatLand main protection**, active
for `refs/heads/main` only. Its bypass and exclusion lists are empty.
The signed fast-forward to `f4fed2618f9b36799592b7cfa9125a7d90bb33be` succeeded.
[Ruleset](https://github.com/RomanSachkovskiy/EatLand/rules/29729438)

| GitHub rule | API type | Expected result |
| --- | --- | --- |
| Require signed commits | `required_signatures` | GitHub must validate commit signatures |
| Require linear history | `required_linear_history` | Reject merge commits |
| Block force pushes | `non_fast_forward` | Reject rewrites of main |
| Restrict deletions | `deletion` | Prevent removal of main |

Leave the bypass list empty. Keep the agreed direct non-force push of a
separately approved, signed commit. Leave mandatory pull requests and
pre-push required status checks disabled. Apply CI after push as
currently configured. The ruleset verifies GitHub-recognized signatures.
The existing CI performs the additional owner-key and identity check. A
workflow changed with the commit still needs an independent review.

Verify the ruleset detail, effective rules and protected status with
read-only API requests. Preserve all four rules.
