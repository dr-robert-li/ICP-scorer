#!/usr/bin/env python3
"""
secrets.py — provider API key storage that is NEVER re-exposed.

Hard security contract (see references/security.md):
  - Keys live ONLY in ~/.icp-scorer/secrets.env, chmod 600.
  - No agent and no Claude turn ever reads a key value. This module LOADS keys into
    os.environ for sibling scripts (enrich.py) to use; it NEVER prints a value.
  - The only thing emitted to stdout is presence booleans and provider names.
  - Applies to all non-Claude providers (OpenRouter / Perplexity / any token).

secrets.env format (KEY=VALUE per line, # comments allowed):
    OPENROUTER_API_KEY=sk-or-...
    PERPLEXITY_API_KEY=...

CLI (safe — never prints a value):
    secrets.py status                 # which known keys are present (bool only)
    secrets.py set OPENROUTER_API_KEY  # reads value from STDIN, writes, chmod 600
    secrets.py has OPENROUTER_API_KEY  # exit 0 if present else 1
    secrets.py delete OPENROUTER_API_KEY
    secrets.py load                    # parse file -> export lines? NO. Use load_into_env() in-process.
"""

import os
import sys
import stat

# Known provider keys this tool may use. Extend as providers are added.
KNOWN_KEYS = ["OPENROUTER_API_KEY", "PERPLEXITY_API_KEY"]


def _root() -> str:
    return os.environ.get("ICP_SCORER_HOME", os.path.expanduser("~/.icp-scorer"))


def secrets_path() -> str:
    return os.path.join(_root(), "secrets.env")


def _parse(path: str) -> dict:
    out = {}
    if not os.path.isfile(path):
        return out
    with open(path, "r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            out[k.strip()] = v.strip()
    return out


def _write(path: str, data: dict) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        for k, v in data.items():
            fh.write(f"{k}={v}\n")
    os.replace(tmp, path)
    os.chmod(path, stat.S_IRUSR | stat.S_IWUSR)  # 0600


# --------------------------------------------------------------------------- #
# In-process API (the ONLY way a key value should ever move)
# --------------------------------------------------------------------------- #

def load_into_env() -> list:
    """
    Load every key from secrets.env into os.environ (if not already set).
    Returns the list of key NAMES loaded — never values. Call this at the top of
    enrich.py; the provider SDK then reads os.environ itself.
    """
    loaded = []
    for k, v in _parse(secrets_path()).items():
        if v and not os.environ.get(k):
            os.environ[k] = v
            loaded.append(k)
    return loaded


def has(key: str) -> bool:
    if os.environ.get(key):
        return True
    return bool(_parse(secrets_path()).get(key))


def status() -> dict:
    present = _parse(secrets_path())
    return {k: (bool(present.get(k)) or bool(os.environ.get(k))) for k in KNOWN_KEYS}


def set_key(key: str, value: str) -> None:
    data = _parse(secrets_path())
    data[key] = value
    _write(secrets_path(), data)


def delete_key(key: str) -> bool:
    data = _parse(secrets_path())
    if key in data:
        del data[key]
        _write(secrets_path(), data)
        return True
    return False


# --------------------------------------------------------------------------- #
# CLI — emits presence/names only, never values
# --------------------------------------------------------------------------- #

def main(argv):
    if not argv:
        print(__doc__)
        return 0
    cmd = argv[0]
    if cmd == "status":
        import json
        st = status()
        print(json.dumps(st, indent=2))
        print(f"\nsecrets file: {secrets_path()}", file=sys.stderr)
    elif cmd == "has":
        return 0 if has(argv[1]) else 1
    elif cmd == "set":
        key = argv[1]
        # Value comes from STDIN so it never appears in argv / process list / history.
        value = sys.stdin.read().strip()
        if not value:
            print("error: no value on stdin", file=sys.stderr)
            return 1
        set_key(key, value)
        print(f"stored {key} (chmod 600). value not echoed.")
    elif cmd == "delete":
        ok = delete_key(argv[1])
        print(f"deleted {argv[1]}" if ok else f"{argv[1]} not present")
    elif cmd == "load":
        names = load_into_env()
        print(f"loaded into env: {names}")  # names only
    else:
        print(f"unknown command: {cmd}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
