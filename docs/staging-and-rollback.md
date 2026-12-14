# Staging copy and rollback path

## Static sites (portfolio, sample sites, company site)

Staging is a Cloudflare Pages preview deploy or the pull request preview GitHub Pages gives for a branch. Nothing reaches the live URL until the preview has been opened and checked.

Rollback: `git revert <sha>` and push, or in Cloudflare Pages pick the last good deployment and promote it. Both take under a minute and neither needs a backup.

## Python apps on PythonAnywhere (clinic, store)

Free PythonAnywhere gives one web app per account, so staging is a second free account with the same code and a copy of the database, or a local run against a copy. Before any deploy:

1. Run the test suite and the smoke test locally against a copy of the database.
2. Keep the previous `wsgi` file and a database dump. `backup.py` in Sawt already does the dump.
3. Deploy, then hit `/healthz` (clinic) or the home page and one real flow.

Rollback: restore the previous wsgi file and the dump, reload the web app. Keep the dump for at least the last two deploys.

## Anything with a database

A second instance and backups before delivery, as Ahmed's rule says. If that needs a paid server, it gets raised with him before delivery instead of being skipped quietly.

## Rollback checklist

- [ ] previous code revision noted (commit sha)
- [ ] previous configuration noted
- [ ] database dump taken and its restore tested
- [ ] the person who would roll back knows the two commands
