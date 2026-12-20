#!/usr/bin/env python3
"""Flush GitHub Contributors graph cache (branch rename dance + empty commit)."""
from __future__ import annotations

import json
import subprocess
import sys
import time
import urllib.error
import urllib.request

SLUG = "zoupuyo-obsidian/obsidian-daily-preview-calendar"
DEFAULT = "main"
TMP = f"{DEFAULT}-cflushtmp"
REPO = r"D:\dev\obsidian-daily-preview-calendar"
GIT = r"C:\Program Files\Git\mingw64\bin\git.exe"


def git_token() -> str:
    p = subprocess.run(
        [GIT, "credential", "fill"],
        input="protocol=https\nhost=github.com\n\n",
        text=True,
        capture_output=True,
        cwd=REPO,
    )
    for line in p.stdout.splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1]
    raise SystemExit("no GitHub token from git credential")


def api(method: str, path: str, data: dict | None = None):
    body = None
    headers = {
        "Authorization": f"Bearer {git_token()}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "contributor-flush",
    }
    if data is not None:
        body = json.dumps(data).encode()
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(
        f"https://api.github.com{path}",
        data=body,
        headers=headers,
        method=method,
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            raw = resp.read()
            return resp.status, (json.loads(raw) if raw else None)
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace")
        raise SystemExit(f"{method} {path} -> {e.code}: {raw[:400]}") from e


def branch_exists(name: str) -> bool:
    try:
        api("GET", f"/repos/{SLUG}/branches/{name}")
        return True
    except SystemExit:
        return False


def flush_cache() -> None:
    if branch_exists(TMP):
        try:
            api("DELETE", f"/repos/{SLUG}/git/refs/heads/{TMP}")
            time.sleep(1)
        except SystemExit:
            pass

    print(f"rename {DEFAULT} -> {TMP}")
    api("POST", f"/repos/{SLUG}/branches/{DEFAULT}/rename", {"new_name": TMP})
    time.sleep(2)

    print(f"rename {TMP} -> {DEFAULT}")
    for attempt in range(5):
        try:
            api("POST", f"/repos/{SLUG}/branches/{TMP}/rename", {"new_name": DEFAULT})
            break
        except SystemExit as err:
            if attempt == 4:
                raise
            print(f"retry {attempt + 1}: {err}")
            time.sleep(2)

    api("PATCH", f"/repos/{SLUG}", {"default_branch": DEFAULT})
    if branch_exists(TMP):
        try:
            api("DELETE", f"/repos/{SLUG}/git/refs/heads/{TMP}")
        except SystemExit:
            pass

    _, repo = api("GET", f"/repos/{SLUG}")
    print("default_branch:", repo.get("default_branch"))


def push_refresh_commit() -> None:
    tree = subprocess.check_output([GIT, "rev-parse", "HEAD^{tree}"], text=True, cwd=REPO).strip()
    parent = subprocess.check_output([GIT, "rev-parse", "HEAD"], text=True, cwd=REPO).strip()
    msg = "chore: refresh GitHub contributors\n"
    new_sha = subprocess.check_output(
        [GIT, "commit-tree", tree, "-p", parent, "-m", msg.strip()],
        cwd=REPO,
        text=True,
    ).strip()
    subprocess.check_call([GIT, "reset", "--hard", new_sha], cwd=REPO)
    subprocess.check_call([GIT, "push", "origin", DEFAULT], cwd=REPO)
    print("pushed refresh commit:", new_sha[:12])


def main() -> int:
    flush_cache()
    push_refresh_commit()
    print("done - recheck Contributors in a private/incognito window")
    return 0


if __name__ == "__main__":
    sys.exit(main())
