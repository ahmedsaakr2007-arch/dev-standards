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

## Where it cannot run

Check the host before adopting this, not after. Error tracking needs the app to open an outbound HTTPS connection to the project's ingest host.

- **PythonAnywhere, free account: no.** Tested on 17 Dec 2026 on the clinic's account: a direct connection to the ingest endpoint never opened, and the same request through the account's own proxy (`http://proxy.server:3128`) came back `403` after `CONNECT`. Free PythonAnywhere only lets an app reach hosts on its own list, which is why `pip` works there and Sentry does not. No setting on our side changes it.
- **PythonAnywhere, paid account:** not tested. Test it the same way before promising it.
- **Hosts that allow outbound** (alwaysdata, Render, Fly, a VPS): fine.

The test is two commands from a shell on the host, before any code goes in:

```
curl -sS -m 8 -o /dev/null -w 'direct:%{http_code}\n' -X POST https://<ingest-host>/api/<project>/envelope/
HTTPS_PROXY=http://proxy.server:3128 curl -sS -m 10 -o /dev/null -w 'proxy:%{http_code}\n' -X POST https://<ingest-host>/api/<project>/envelope/
```

`direct:000` and `proxy:403` mean no. A `200` or `401` back means the host reached it (401 is an empty envelope refused, not a network failure).

A project that cannot reach a tracker keeps its host's error log, which records the traceback. That is a fair answer for a demo, and it is written down rather than assumed. Do not wire a tracker into a host that cannot send: an app that tries on every error and waits for retries that always fail is worse than one that does not try.

## The wiring stays inert

The module does nothing without `SENTRY_DSN`, so it can sit in a project on a host that cannot send, with the DSN unset. That is deliberate: moving to a host that allows outbound is then one environment variable, not a rebuild.

## Checking it in the dashboard

- The issue shows the route, the release and the frame that raised.
- The message reads `[withheld]`.
- The event has no `vars`, no `request.data`, no `cookies`, no `user`.
