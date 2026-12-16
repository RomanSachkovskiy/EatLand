# Proposed main ruleset

For the reviewed baseline, GitHub's repository Rulesets endpoint and effective
rules endpoint for `main` each returned zero rules. The branch endpoint
reported `protected: false`. GitHub supports rulesets for public repositories
on GitHub Free. [GitHub ruleset availability](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/about-rulesets)

Propose one active **branch** ruleset targeting exactly `refs/heads/main`:

| GitHub rule | Expected result |
| --- | --- |
| Require signed commits | GitHub must validate commit signatures |
| Require linear history | Reject merge commits |
| Block force pushes | Reject rewrites of main |
| Restrict deletions | Prevent removal of main |

Leave the bypass list empty. Keep the agreed direct non-force push of a
separately approved, signed commit. Leave mandatory pull requests and
pre-push required status checks outside this proposal. Apply CI after push as
currently configured. The ruleset verifies GitHub-recognized signatures.
The existing CI performs the additional owner-key and identity check. A
workflow changed with the commit still needs an independent review.

After separate owner approval, create the ruleset and verify its effective
rules on `main`. Check the expected outcomes with a disposable target or
separately approved validation. Do not probe by force-pushing to or attempting
to delete production main.
