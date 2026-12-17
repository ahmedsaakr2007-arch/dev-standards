# Error tracking

Gate 5 of [the six gates](../README.md). A problem has to reach us before the client reports it, and it has to arrive without the client's data attached.

## What we use

Sentry, Developer plan. Free, no card: sign in with GitHub. The plan gives 5,000 errors a month and one seat; a new organization also gets a large one-off onboarding allowance, so the first month is far above 5,000. Replays, traces and profiles stay off: they are the features that turn free into expensive.

One project per app (`clinic`, `sawt`), each with its own DSN.

## The two rules

1. **The DSN lives in the host's environment, never in the source.** `SENTRY_DSN` on the host (PythonAnywhere: the web app's environment variables), read once at boot. A DSN is not a password, but it is an open door to the project's quota, and a public repository should not hand one out.
2. **Nothing that could identify a person leaves the app.** Not a name, not a phone number, not a note, not a chat line.

## What is collected, and what is not

| | |
| --- | --- |
| collected | the exception type, the stack trace with its line numbers, the route template, the release, the environment |
| not collected | request bodies, cookies, request headers, query strings, local variables, the user, `extra` |
| scrubbed again in `before_send` | breadcrumbs keep where and when, never what was said; tags and the source lines beside a frame lose anything shaped like an email, a phone number, a quoted string, a name or Arabic text |
| withheld | the error's own message |

The message is withheld rather than scrubbed because a message is free text, and free text is exactly where a patient's note or a chat line would ride along. The type, the route and the line that raised are what find the bug. The full message stays in the host's error log, which is where a developer looks anyway.

## Adopting it

1. Copy `python/observability.py` into the project unchanged.
2. Call `observability.init_app(app)` where the Flask app is created.
3. Add `sentry-sdk==3.1.0` to the requirements the host installs.
4. Copy the project's DSN from Sentry into the host's `SENTRY_DSN` and reload the app. Nothing in the repository changes.
5. Prove it, once per app: raise a real error through the app, open the dashboard, and see the event with its stack trace. An assumed event is not an event.
6. Keep `tests/test_observability.py`. It fails if the scrubber is removed, if local variables start being sent, or if reporting starts up without a DSN.

## Checking it in the dashboard

- The issue shows the route, the release and the frame that raised.
- The message reads `[withheld]`.
- The event has no `vars`, no `request.data`, no `cookies`, no `user`.
