# Known maintenance

Things that are not broken today and will be, with the date they were written down. Each entry says what will happen, how it will look, and what to do.

## 2026-12-18 — the GitHub Actions Node 20 retirement

`actions/checkout@v4` and `actions/setup-python@v5` in `ci-python.yml` still target Node 20. GitHub deprecated it on 19 September 2025 and currently forces those actions onto Node 24, which is why every run shows one warning and nothing else.

What it will look like when it bites: the warning turns into an error, or the action stops running, and every project's build goes red at once for a reason that has nothing to do with its code.

What to do: bump both actions to the version that targets Node 24 in `ci-python.yml`, and in the other `ci-*.yml` workflows while you are there, then re-run one job per repo to confirm. It is a workflow change, so it needs a token with the `workflow` scope.

## 2026-12-18 — a repo-scope token cannot change a workflow file

GitHub refuses a push that touches `.github/workflows/` from a personal access token that does not carry the `workflow` scope, with "refusing to allow a Personal Access Token to create or update workflow". It looks like a permissions problem on the repository; it is the scope on the token. Mint CI tokens with `repo` and `workflow`.

## Allowlists are emptied, never extended

`.github/audit-allowlist.txt` in a project carries a review-by date that fails the audit job itself once it passes. If the thing that made the list necessary goes away, such as a project moving to a newer Python that installs the fixed dependency, empty the file rather than moving the date. An allowlist that gets extended is one that never gets emptied.
