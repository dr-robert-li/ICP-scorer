#!/usr/bin/env python3
"""
icp_store.py — single source of truth for ICP-scorer persistent state.

All state lives under ~/.icp-scorer/ (portable across projects):

    ~/.icp-scorer/
    ├── secrets.env                 # chmod 600; KEYS ONLY (managed by secrets.py, never read here)
    ├── icps/<icp-slug>/
    │   ├── rubric.json             # CURRENT versioned rubric
    │   └── versions/<ts>.json      # timestamped history
    ├── calibration/<icp-slug>.json # feedback log + applied adjustments
    └── runs/<ts>-<icp-slug>/       # per-run output bundle

This module is pure filesystem + hashing. It NEVER touches secrets.env and never
makes a network call. Invoked by path via ${CLAUDE_PLUGIN_ROOT}/shared/icp_store.py
from each skill's scripts, or imported.

CLI:
    icp_store.py list-icps
    icp_store.py save-rubric <icp-slug> <rubric.json path|->
    icp_store.py load-rubric <icp-slug>
    icp_store.py new-run <icp-slug>
    icp_store.py stable-id '<json lead obj>'
"""

import os
import sys
import json
import re
import hashlib
from datetime import datetime, timezone


# --------------------------------------------------------------------------- #
# Paths
# --------------------------------------------------------------------------- #

def root() -> str:
    """Root state dir. Override with ICP_SCORER_HOME (used by tests)."""
    return os.environ.get("ICP_SCORER_HOME", os.path.expanduser("~/.icp-scorer"))


def _ensure(path: str) -> str:
    os.makedirs(path, exist_ok=True)
    return path


def icps_dir() -> str:
    return _ensure(os.path.join(root(), "icps"))


def icp_dir(slug: str) -> str:
    return _ensure(os.path.join(icps_dir(), slugify(slug)))


def rubric_path(slug: str) -> str:
    return os.path.join(icp_dir(slug), "rubric.json")


def versions_dir(slug: str) -> str:
    return _ensure(os.path.join(icp_dir(slug), "versions"))


def calibration_dir() -> str:
    return _ensure(os.path.join(root(), "calibration"))


def calibration_path(slug: str) -> str:
    return os.path.join(calibration_dir(), f"{slugify(slug)}.json")


def runs_dir() -> str:
    return _ensure(os.path.join(root(), "runs"))


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #

def now_ts() -> str:
    """UTC timestamp safe for filenames: 2026-06-10T14-30-05Z."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H-%M-%SZ")


def slugify(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", str(text).strip().lower())
    return re.sub(r"-+", "-", s).strip("-") or "icp"


def _read_json(path: str):
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def _write_json(path: str, obj) -> None:
    _ensure(os.path.dirname(path))
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, indent=2, ensure_ascii=False)
    os.replace(tmp, path)  # atomic


# --------------------------------------------------------------------------- #
# Rubric
# --------------------------------------------------------------------------- #

def list_icps() -> list:
    base = icps_dir()
    out = []
    for name in sorted(os.listdir(base)):
        rp = os.path.join(base, name, "rubric.json")
        if os.path.isfile(rp):
            try:
                r = _read_json(rp)
                out.append({"slug": name, "motion": r.get("motion"),
                            "version_ts": r.get("version_ts")})
            except Exception:
                out.append({"slug": name, "motion": None, "version_ts": None})
    return out


def save_rubric(slug: str, rubric: dict) -> str:
    """Write current rubric.json AND a timestamped version. Returns version ts."""
    slug = slugify(slug)
    ts = now_ts()
    rubric = dict(rubric)
    rubric.setdefault("icp", slug)
    rubric["version_ts"] = ts
    _write_json(rubric_path(slug), rubric)
    _write_json(os.path.join(versions_dir(slug), f"{ts}.json"), rubric)
    return ts


def load_rubric(slug: str) -> dict:
    return _read_json(rubric_path(slug))


def rubric_exists(slug: str) -> bool:
    return os.path.isfile(rubric_path(slugify(slug)))


# --------------------------------------------------------------------------- #
# Runs + per-lead checkpoints
# --------------------------------------------------------------------------- #

def new_run(slug: str) -> str:
    """Create runs/<ts>-<slug>/ with leads/, enrich/, judgments/ subdirs. Returns abs path."""
    slug = slugify(slug)
    path = os.path.join(runs_dir(), f"{now_ts()}-{slug}")
    _ensure(os.path.join(path, "leads"))
    _ensure(os.path.join(path, "enrich"))
    _ensure(os.path.join(path, "judgments"))
    return path


def lead_path(run_dir: str, stable_id: str) -> str:
    return os.path.join(run_dir, "leads", f"{stable_id}.json")


def enrich_path(run_dir: str, stable_id: str) -> str:
    return os.path.join(run_dir, "enrich", f"{stable_id}.json")


def judgment_path(run_dir: str, stable_id: str) -> str:
    """Agent-written per-category judgment (no-key scoring path). See fanout.md schema."""
    return os.path.join(run_dir, "judgments", f"{stable_id}.json")


def lead_exists(run_dir: str, stable_id: str) -> bool:
    """Checkpoint-skip predicate: True if this lead already scored (crash-safe resume)."""
    return os.path.isfile(lead_path(run_dir, stable_id))


def save_lead(run_dir: str, lead: dict) -> None:
    _write_json(lead_path(run_dir, lead["stable_id"]), lead)


def load_lead(run_dir: str, stable_id: str) -> dict:
    return _read_json(lead_path(run_dir, stable_id))


def load_all_leads(run_dir: str) -> list:
    """All per-lead JSONs in a run, sorted by aggregate desc (for output build)."""
    ldir = os.path.join(run_dir, "leads")
    leads = []
    if os.path.isdir(ldir):
        for fn in os.listdir(ldir):
            if fn.endswith(".json"):
                leads.append(_read_json(os.path.join(ldir, fn)))
    leads.sort(key=lambda x: x.get("aggregate", 0), reverse=True)
    return leads


# --------------------------------------------------------------------------- #
# Identity
# --------------------------------------------------------------------------- #

def _norm(s) -> str:
    return re.sub(r"\s+", " ", str(s or "").strip().lower())


def _domain(raw) -> str:
    """Best-effort domain extraction from a url/email/string for identity."""
    s = _norm(raw)
    if not s:
        return ""
    if "@" in s:
        s = s.split("@", 1)[1]
    s = re.sub(r"^https?://", "", s)
    s = re.sub(r"^www\.", "", s)
    return s.split("/", 1)[0]


def stable_id(lead: dict) -> str:
    """
    Deterministic per-lead id. Same row -> same id across runs (reproducibility +
    checkpoint resume), but DISTINCT contacts at the same company stay distinct.
    Specificity order: email (per-person) > domain+name > domain > company+name.
    dupe_id() (domain-level) is what groups same-account leads — not this.
    """
    email = _norm(lead.get("email"))
    domain = _domain(lead.get("domain") or lead.get("url") or lead.get("website")
                     or lead.get("email"))
    name = _norm(lead.get("name"))
    if email:
        basis = "e:" + email
    elif domain and name:
        basis = "dn:" + domain + "|" + name
    elif domain:
        basis = "d:" + domain
    else:
        basis = "n:" + _norm(lead.get("company") or lead.get("name")) + "|" + name
    return hashlib.sha1(basis.encode("utf-8")).hexdigest()[:16]


def dupe_id(lead: dict) -> str:
    """
    Coarser identity for dedup column when resolution is declined: collapse to the
    account/domain so dupes of the same company share a hash (R-Q14).
    """
    domain = _domain(lead.get("domain") or lead.get("url") or lead.get("website")
                     or lead.get("email"))
    basis = domain or _norm(lead.get("company") or lead.get("name"))
    return hashlib.sha1(("dupe:" + basis).encode("utf-8")).hexdigest()[:12]


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #

def main(argv):
    if not argv:
        print(__doc__)
        return 0
    cmd = argv[0]
    if cmd == "list-icps":
        print(json.dumps(list_icps(), indent=2))
    elif cmd == "save-rubric":
        slug, src = argv[1], argv[2]
        data = sys.stdin.read() if src == "-" else open(src).read()
        ts = save_rubric(slug, json.loads(data))
        print(json.dumps({"saved": slug, "version_ts": ts, "path": rubric_path(slug)}))
    elif cmd == "load-rubric":
        print(json.dumps(load_rubric(argv[1]), indent=2))
    elif cmd == "new-run":
        print(new_run(argv[1]))
    elif cmd == "stable-id":
        print(stable_id(json.loads(argv[1])))
    else:
        print(f"unknown command: {cmd}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
