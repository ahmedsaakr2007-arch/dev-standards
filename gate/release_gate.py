#!/usr/bin/env python3
"""Release gate: prove a clean checkout serves the site, then verify the live URL."""
from __future__ import annotations

import argparse
import glob
import importlib
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path.cwd()
DEFAULT_FORBID = ["*.db", "*.sqlite", "*.sqlite3", "instance/", ".env"]
DEFAULT_TIMEOUT = 25


def log(message):
    print(message, flush=True)


def load_config(path):
    config = json.loads(Path(path).read_text(encoding="utf-8"))
    if not config.get("pages"):
        raise SystemExit("release-gate: the config needs at least one page to check")
    return config


def fill(value, tmp):
    return str(value).replace("{tmp}", tmp).replace("{root}", str(ROOT))


def run_commands(commands, tmp, env):
    for command in commands or []:
        command = fill(command, tmp)
        log(f"$ {command}")
        result = subprocess.run(command, shell=True, env=env, cwd=str(ROOT))
        if result.returncode != 0:
            raise SystemExit(f"release-gate: command failed ({result.returncode}): {command}")


def assert_clean_checkout(patterns):
    found = []
    for pattern in patterns:
        for match in glob.glob(pattern, recursive=True):
            if ".git" in Path(match).parts:
                continue
            found.append(match)
    if found:
        raise SystemExit(
            "release-gate: a clean checkout must not carry a database or a local env: "
            + ", ".join(sorted(set(found)))
        )
    log(f"clean checkout: none of {', '.join(patterns)} present")


def fetch(url, timeout=DEFAULT_TIMEOUT):
    request = urllib.request.Request(
        url, headers={"User-Agent": "instinct-release-gate", "Cache-Control": "no-cache"}
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, response.headers.get("Content-Type", ""), response.read().decode("utf-8", "replace"), response.geturl()
    except urllib.error.HTTPError as error:
        return error.code, error.headers.get("Content-Type", ""), error.read().decode("utf-8", "replace"), url


def check_page(page, get):
    path = page["path"]
    status, content_type, body, final_url = get(path)
    expected = page.get("status", 200)
    problems = []
    if status != expected:
        problems.append(f"HTTP {status} (expected {expected})")
    if page.get("html", True) and "html" not in content_type.lower():
        problems.append(f"content-type {content_type or 'missing'} (expected HTML)")
    final_path = urllib.parse.urlsplit(final_url).path or "/"
    if final_path.rstrip("/") != path.rstrip("/") and not page.get("allow_redirect"):
        problems.append(f"redirected to {final_url}")
    missing = [marker for marker in page.get("contains", []) if marker not in body]
    if missing:
        problems.append(f"missing rendered content: {missing}")
    return problems


def verify_all(pages, get):
    failures = {}
    for page in pages:
        problems = check_page(page, get)
        if problems:
            failures[page["path"]] = problems
            log(f"FAIL {page['path']}: {'; '.join(problems)}")
        else:
            log(f"PASS {page['path']}: rendered, markers present")
    return failures


def boot_python(config, tmp, env):
    for key, value in (config.get("env") or {}).items():
        env[key] = fill(value, tmp)
        os.environ[key] = env[key]
    entrypoint = config.get("entrypoint")
    app = None
    if entrypoint:
        module = importlib.import_module(entrypoint)
        app = getattr(module, "app", None) or getattr(module, "application", None)
    else:
        for name in ("app", "flask_app", "server", "main", "wsgi"):
            try:
                module = importlib.import_module(name)
            except ImportError:
                continue
            factory = getattr(module, "create_app", None)
            app = factory() if callable(factory) else getattr(module, "app", None) or getattr(module, "application", None)
            if app is not None:
                break
    if app is None:
        raise SystemExit("release-gate: no Flask app found to boot")
    log(f"booted {entrypoint or 'the app'} from a clean checkout")
    return app


def flask_getter(app):
    client = app.test_client()

    def get(path):
        response = client.get(path, base_url="https://release-gate.invalid", follow_redirects=False)
        return response.status_code, response.content_type or "", response.get_data(as_text=True), path

    return get


def static_getter(config, tmp):
    port = int(os.environ.get("RELEASE_GATE_PORT", "5099"))
    directory = fill(config.get("dir", "."), tmp)
    server = subprocess.Popen(
        [sys.executable, "-m", "http.server", str(port), "--directory", directory],
        cwd=str(ROOT),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    time.sleep(2)

    def get(path):
        return fetch(f"http://127.0.0.1:{port}{path}")

    return get, server


def premerge(config):
    assert_clean_checkout(config.get("forbid", DEFAULT_FORBID))
    server = None
    with tempfile.TemporaryDirectory(prefix="release-gate-") as tmp:
        env = dict(os.environ)
        env.setdefault("PYTHONUNBUFFERED", "1")
        run_commands(config.get("install"), tmp, env)
        run_commands(config.get("setup"), tmp, env)
        if config.get("runtime", "python") == "python":
            sys.path.insert(0, str(ROOT))
            try:
                app = boot_python(config, tmp, env)
            except SystemExit:
                raise
            except Exception as error:
                raise SystemExit(
                    f"release-gate: the deployment entrypoint failed to start from a clean checkout: "
                    f"{type(error).__name__}: {error}"
                )
            get = flask_getter(app)
        else:
            get, server = static_getter(config, tmp)
        try:
            failures = verify_all(config["pages"], get)
        finally:
            if server is not None:
                server.terminate()
    if failures:
        raise SystemExit(f"release-gate: the clean checkout does not serve the site: {sorted(failures)}")
    log("pre-merge gate: a clean checkout serves the storefront and the read-only page")


def stamp_check(config, url, sha, failures):
    if not (config.get("stamp") and sha):
        return
    status, _, body, _ = fetch(url + config["stamp"])
    served = ""
    try:
        served = str(json.loads(body).get("sha") or "")
    except (ValueError, AttributeError):
        served = body.strip()[:80]
    if status != 200:
        failures[config["stamp"]] = [f"HTTP {status}"]
        return
    if served and (sha.startswith(served) or served.startswith(sha[:12])):
        log(f"PASS {config['stamp']}: serving commit {served[:7]}")
        return
    message = f"serving {served or 'unknown'}, expected {sha[:7]}"
    if config.get("require_stamp"):
        failures[config["stamp"]] = [message]
    else:
        log(f"note: {message} (this property does not require a release stamp yet)")


def live(config, wait_seconds, sha, settle):
    url = config["url"].rstrip("/")
    deadline = time.time() + wait_seconds
    if settle and not config.get("stamp"):
        log(f"settling {settle}s before the first live check")
        time.sleep(min(settle, wait_seconds))
    attempt = 0
    while True:
        attempt += 1
        log(f"live check {attempt}: {url}")
        failures = verify_all(config["pages"], lambda path: fetch(url + path))
        if not failures:
            stamp_check(config, url, sha, failures)
        if not failures:
            log(f"live gate: {url} serves the site")
            return
        if time.time() >= deadline:
            raise SystemExit(f"release-gate: the live site is not healthy: {sorted(failures)}")
        time.sleep(15)


def main():
    parser = argparse.ArgumentParser(description="release gate")
    parser.add_argument("mode", choices=["premerge", "live"])
    parser.add_argument("--config", default=".release-gate.json")
    parser.add_argument("--wait", type=int, default=300, help="seconds to keep checking the live site")
    parser.add_argument("--settle", type=int, default=60, help="seconds to let a deploy land before the first check")
    parser.add_argument("--sha", default="", help="commit the live site should be serving")
    args = parser.parse_args()
    config = load_config(args.config)
    log(f"release gate: {config.get('runtime', 'python')} / {config['url']}")
    if args.mode == "premerge":
        premerge(config)
    else:
        live(config, args.wait, args.sha, args.settle)


if __name__ == "__main__":
    main()
