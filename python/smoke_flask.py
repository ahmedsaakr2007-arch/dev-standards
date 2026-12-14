"""Smoke test: boot the app and check its pages answer without a server error."""

from __future__ import annotations

import importlib
import os
import sys

MODULES = ("app", "flask_app", "server", "main", "wsgi")
MAX_ROUTES = 12


def load_app():
    for name in MODULES:
        try:
            module = importlib.import_module(name)
        except ImportError:
            continue
        factory = getattr(module, "create_app", None)
        if callable(factory):
            return factory()
        for attr in ("app", "application"):
            candidate = getattr(module, attr, None)
            if candidate is not None and hasattr(candidate, "url_map"):
                return candidate
    raise SystemExit("smoke: no Flask app found in " + ", ".join(MODULES))


def main() -> int:
    for key, value in os.environ.items():
        if key.startswith("SMOKE_ENV_"):
            os.environ[key[len("SMOKE_ENV_") :]] = value

    sys.path.insert(0, os.getcwd())
    app = load_app()
    app.config.update(TESTING=True)

    routes = []
    for rule in app.url_map.iter_rules():
        if "GET" not in rule.methods or rule.arguments:
            continue
        if rule.rule.startswith("/static"):
            continue
        routes.append(rule.rule)
    routes = routes[:MAX_ROUTES] or ["/"]

    failures = []
    with app.test_client() as client:
        for route in routes:
            try:
                response = client.get(route, follow_redirects=False)
            except Exception as error:
                failures.append(f"{route} raised {type(error).__name__}: {error}")
                continue
            if response.status_code >= 500:
                failures.append(f"{route} returned {response.status_code}")
            print(f"{response.status_code} {route}")

    if failures:
        print("smoke failed:", file=sys.stderr)
        for failure in failures:
            print(f"  {failure}", file=sys.stderr)
        return 1
    print(f"smoke ok: {len(routes)} routes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
