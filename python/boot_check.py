#!/usr/bin/env python3
"""Boot a web app from a clean checkout and prove it serves its home page.

This exists because a deployment once took a live site down when the seed database was
missing: the tests passed because they built their own fixtures, and the app could not
start without a database that was never committed.

    python boot_check.py --start "python app.py" --path / --contains "<div"

Fails, with a non-zero exit, when:
  - the checkout carries a database or a local env file (a clean deploy would not),
  - the app does not open its port within --wait seconds,
  - the page does not answer 200 with HTML,
  - any --contains marker is missing from the page.
"""
from __future__ import annotations

import argparse
import glob
import re
import os
import shlex
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

DEFAULT_FORBID = "*.db,*.sqlite,*.sqlite3,instance/,.env"


def fail(message: str) -> "NoReturn":
    print(f"boot check failed: {message}", flush=True)
    raise SystemExit(1)


def assert_clean_checkout(patterns: list[str]) -> None:
    found: list[str] = []
    for pattern in patterns:
        for match in glob.glob(pattern, recursive=True):
            if ".git" in match.split(os.sep):
                continue
            found.append(match)
    if found:
        fail("a clean checkout must not carry a database or a local env: " + ", ".join(sorted(set(found))))
    print(f"clean checkout: none of {', '.join(patterns)} present", flush=True)


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def wait_for_port(port: int, seconds: float, proc: subprocess.Popen) -> None:
    deadline = time.time() + seconds
    while time.time() < deadline:
        if proc.poll() is not None:
            fail(f"the app exited before it opened port {port} (exit {proc.returncode})")
        with socket.socket() as sock:
            if sock.connect_ex(("127.0.0.1", port)) == 0:
                return
        time.sleep(0.5)
    fail(f"the app did not open port {port} within {int(seconds)}s")


REF = re.compile(r"""(?:src|href)\s*=\s*["\']([^"'#]+)["\']""", re.I)
CSS_URL = re.compile(r"""url\(\s*["\']?([^")\']+)["\']?\s*\)""")


def fetch(url: str, timeout: int = 20) -> tuple[int, str, bytes]:
    request = urllib.request.Request(url, headers={"User-Agent": "boot-check"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, response.headers.get("Content-Type", ""), response.read()
    except urllib.error.HTTPError as error:
        return error.code, error.headers.get("Content-Type", ""), b""
    except Exception:
        return 0, "", b""


def same_origin(target: str, port: int) -> bool:
    if target.startswith("//"):
        return False
    if re.match(r"^[a-z]+:", target, re.I):
        return target.startswith(f"http://127.0.0.1:{port}") or target.startswith(f"http://localhost:{port}")
    return not target.startswith(("mailto:", "tel:", "data:", "javascript:"))


def check_assets(port: int, path: str, body: str) -> list[str]:
    """Every asset the page pulls from this server has to exist, not just the page itself.

    CSS url() references are resolved against the stylesheet that declares them, not against
    the page, because that is how a browser resolves them.
    """
    base = f"http://127.0.0.1:{port}"
    page_url = base + path
    seen: set[str] = set()
    missing: list[str] = []
    queue: list[tuple[str, str]] = [(t.strip(), page_url) for t in REF.findall(body) if t.strip()]

    for _ in range(600):
        if not queue:
            break
        target, base_url = queue.pop(0)
        if not same_origin(target, port):
            continue
        url = urllib.parse.urljoin(base_url, target)
        if not url.startswith(base):
            continue
        if url in seen:
            continue
        seen.add(url)
        status, content_type, payload = fetch(url)
        if status != 200:
            missing.append(f"{status or 'no answer'} {target}")
            continue
        if "css" in content_type.lower():
            for inner in CSS_URL.findall(payload.decode("utf-8", "replace")):
                inner = inner.strip()
                if inner and not inner.startswith("data:"):
                    queue.append((inner, url))
    return missing


def main() -> int:
    parser = argparse.ArgumentParser(description="boot a web app from a clean checkout")
    parser.add_argument("--start", default="python app.py", help="command that starts the app")
    parser.add_argument("--path", default="/", help="page to fetch once it is up")
    parser.add_argument("--contains", default="", help="comma separated markers the page must contain")
    parser.add_argument("--forbid", default=DEFAULT_FORBID, help="comma separated globs a clean checkout must not carry")
    parser.add_argument("--env", default="", help="extra KEY=VALUE pairs, comma separated")
    parser.add_argument("--wait", type=int, default=90, help="seconds to wait for the port")
    parser.add_argument("--port-env", default="PORT", help="environment variable the app reads its port from")
    parser.add_argument("--assets", action="store_true", help="also require every asset the page references to answer 200")
    parser.add_argument("--ready-window", type=float, default=60.0, help="seconds to keep retrying the page before calling a non-200 a failure")
    args = parser.parse_args()

    assert_clean_checkout([p for p in args.forbid.split(",") if p])

    port = free_port()
    tmp = tempfile.mkdtemp(prefix="boot-check-")
    env = dict(os.environ)
    env[args.port_env] = str(port)
    env.setdefault("APP_DB", os.path.join(tmp, "boot.db"))
    env.setdefault("NO_BROWSER", "1")
    env.setdefault("PYTHONUNBUFFERED", "1")
    for pair in [p for p in args.env.split(",") if p]:
        key, _, value = pair.partition("=")
        env[key.strip()] = value.strip().replace("{tmp}", tmp)

    command = args.start.replace("{port}", str(port)).replace("{tmp}", tmp)
    print(f"$ {command}  (port {port})", flush=True)
    proc = subprocess.Popen(shlex.split(command), env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    try:
        wait_for_port(port, args.wait, proc)
        url = f"http://127.0.0.1:{port}{args.path}"
        # A cold checkout seeds its database on the first request and can answer 503
        # while it does. Retry inside a bounded window and print what each attempt got,
        # so a genuinely slow start shows its timing instead of failing on the first hit.
        deadline = time.time() + args.ready_window
        attempt = 0
        while True:
            attempt += 1
            started = time.time()
            try:
                with urllib.request.urlopen(url, timeout=30) as response:
                    status = response.status
                    content_type = response.headers.get("Content-Type", "")
                    body = response.read().decode("utf-8", "replace")
                detail = ""
            except urllib.error.HTTPError as error:
                status, content_type, body = error.code, error.headers.get("Content-Type", ""), ""
                detail = f"HTTP {error.code}"
            except Exception as error:
                status, content_type, body = 0, "", ""
                detail = f"{type(error).__name__}: {error}"
            took = time.time() - started
            if status == 200:
                print(f"boot check: {args.path} answered 200 on attempt {attempt} after {took:.1f}s", flush=True)
                break
            print(f"boot check: attempt {attempt} got {detail or 'no answer'} after {took:.1f}s", flush=True)
            if time.time() >= deadline:
                fail(f"{args.path} still not 200 after {attempt} attempt(s) in {args.ready_window:.0f}s ({detail or 'no answer'})")
            time.sleep(2)
        if "html" not in content_type.lower():
            fail(f"{args.path} answered {content_type or 'no content type'}, not HTML")
        missing = [m for m in [x for x in args.contains.split(",") if x] if m not in body]
        if missing:
            fail(f"{args.path} is missing {missing}")
        print(f"boot check: a clean checkout serves {args.path} ({len(body)} bytes)", flush=True)
        if args.assets:
            missing = check_assets(port, args.path, body)
            if missing:
                fail(f"the page references {len(missing)} asset(s) that do not answer: {missing[:8]}")
            print("asset check: every asset the page references answers", flush=True)
        return 0
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()


if __name__ == "__main__":
    raise SystemExit(main())
