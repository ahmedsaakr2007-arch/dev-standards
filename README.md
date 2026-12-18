# dev-standards

Shared lint, test and CI setup for Ahmed's projects. The rules live here once, and every project calls them, so a change here reaches all of them.

## The six gates

1. **Linter and formatter.** ESLint and Prettier for JS/TS, ruff and black for Python. One shared config, so a new project starts compliant.
2. **Automated tests before delivery.** Unit tests for the logic, plus a smoke test that boots the app or serves the site and checks the real pages answer.
3. **CI on every push.** GitHub Actions runs lint, tests, dependency audit and secret scanning. Any failure fails the build. Nothing is a warning.
4. **Staging and rollback.** A second copy to look at before it reaches users, and a written path back. See [docs/staging-and-rollback.md](docs/staging-and-rollback.md).
5. **Error tracking.** Free tier only, so a problem surfaces before the client reports it, and nothing that identifies a person goes with it: DSN in the host's environment, no bodies, no cookies, no local variables, no message. One real error seen in the dashboard with its stack trace before delivery counts as proof. Check the host first: free PythonAnywhere refuses outbound connections to the tracker's ingest host, a direct connection never opens and its own proxy answers 403 after CONNECT, so error tracking is not available there (see the doc for the two-command test). See [docs/error-tracking.md](docs/error-tracking.md) and `python/observability.py`.
6. **Encryption.** Passwords hashed with Argon2id, sensitive fields encrypted with AES-256-GCM, keys out of the database, TLS only. One standard, one module to copy, one test that proves it. See [docs/crypto-standard.md](docs/crypto-standard.md) and `python/crypto_std.py`.

## Adopting it in a project

1. Copy the caller workflow that matches the project from `templates/` to `.github/workflows/ci.yml`.
2. Copy the config the project needs to its root: `js/eslint.config.mjs`, `js/.prettierrc.json`, `python/ruff.toml`, `python/black.toml`.
3. Add the dev dependencies to `package.json` (JS) or `requirements-dev.txt` (Python).
4. Push. The first run tells you what is already clean and what needs a decision.
5. For anything holding a password or personal data, copy `python/crypto_std.py` and follow [docs/crypto-standard.md](docs/crypto-standard.md), including its three tests.
6. Copy `python/observability.py`, call `observability.init_app(app)`, put the DSN in the host's environment and follow [docs/error-tracking.md](docs/error-tracking.md).

## Profiles

- `legacy` for projects that already exist: ruff checks for real errors only (undefined names, syntax, broken comparisons), and the formatter is available but not gating, so a live site is not reformatted for style.
- `strict` for new projects: the full rule set plus formatting.

## What each workflow runs

| Workflow | Jobs |
| --- | --- |
| `ci-python.yml` | ruff and black, pytest, boot-and-hit-pages smoke test, pip-audit, gitleaks |
| `ci-node.yml` | eslint and prettier, npm test, npm audit, gitleaks |
| `ci-static.yml` | every page and local asset answers over a real HTTP server, eslint and prettier when a package.json exists, gitleaks |
| `ci-cpp.yml` | g++ with -Wall -Wextra on every source, then anything in tests/, gitleaks |
| `ci-dart.yml` | flutter analyze and flutter test, gitleaks |

## Rules that keep it safe

- A linter never gets to change how a live site behaves. Fix the config, or the code where the change is provably safe.
- No heavy tests against a live third-party server without its owner's consent.
- Free tooling and free tiers only.
- No comments in application code, as Ahmed asked.
- Known maintenance that will break later, written down with its date: [docs/known-maintenance.md](docs/known-maintenance.md).
