#!/usr/bin/env python3
"""
parse.py — Stage 1: read a raw lead list, auto-detect each row, assign a stable_id.

Auto-detects per row: email / URL-or-domain / company name / LinkedIn URL. Accepts a
CSV (with or without header) or a plain newline list. Malformed rows are dropped to
dropped_rows.csv (disclosed at end), never silently lost (R-Q15).

Usage:
    parse.py --in <leads.csv|leads.txt> --run <run_dir> [--out leads.json]

Writes leads.json (array of {stable_id,name,company,domain,url,email,linkedin,raw})
and <run_dir>/dropped_rows.csv. Prints a JSON summary.
"""

import os
import re
import sys
import csv
import json
import argparse

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(_HERE, "..", "..", "..", "shared")))
import icp_store  # noqa: E402

EMAIL_RE = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
URL_RE = re.compile(r"\b((?:https?://)?(?:www\.)?[a-z0-9.-]+\.[a-z]{2,}(?:/\S*)?)\b", re.I)


def _classify_token(tok: str, field: dict) -> None:
    tok = tok.strip().strip('"')
    if not tok:
        return
    low = tok.lower()
    if "linkedin.com" in low:
        field["linkedin"] = tok
    elif EMAIL_RE.fullmatch(tok) or (EMAIL_RE.search(tok) and "@" in tok):
        field["email"] = EMAIL_RE.search(tok).group(0)
    elif URL_RE.fullmatch(tok) or low.startswith("http") or re.search(r"\.[a-z]{2,}$", low):
        m = URL_RE.search(tok)
        if m:
            field["url"] = m.group(1)
    else:
        # non-machine token -> treat as a name/company
        field.setdefault("name", tok)


def parse_row(cells: list) -> dict:
    field = {}
    for c in cells:
        _classify_token(c, field)
    # derive domain + company
    if field.get("url") or field.get("email"):
        field["domain"] = icp_store._domain(field.get("url") or field.get("email"))
    field.setdefault("company", field.get("name"))
    field["raw"] = " | ".join(str(c) for c in cells if str(c).strip())
    return field


def is_valid(field: dict) -> bool:
    # need at least one resolvable identity: domain/email/url or a name/company
    return bool(field.get("domain") or field.get("email") or field.get("url")
                or field.get("name") or field.get("company"))


def read_rows(path: str) -> list:
    rows = []
    with open(path, newline="", encoding="utf-8") as fh:
        sample = fh.read(2048)
        fh.seek(0)
        if "," in sample or "\t" in sample:
            dialect = csv.Sniffer().sniff(sample, delimiters=",\t") if sample.strip() else csv.excel
            reader = csv.reader(fh, dialect)
            for r in reader:
                rows.append(r)
        else:
            for line in fh:
                if line.strip():
                    rows.append([line.strip()])
    return rows


def looks_like_header(cells: list) -> bool:
    joined = " ".join(cells).lower()
    return any(h in joined for h in ("name", "company", "email", "domain", "website", "url")) \
        and not any(EMAIL_RE.search(c) for c in cells)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="inp", required=True)
    ap.add_argument("--run", required=True)
    ap.add_argument("--out", default=None)
    args = ap.parse_args(argv)

    rows = read_rows(args.inp)
    if rows and looks_like_header(rows[0]):
        rows = rows[1:]

    leads, dropped = [], []
    seen = set()
    for r in rows:
        f = parse_row(r)
        if not is_valid(f):
            dropped.append(r)
            continue
        f["stable_id"] = icp_store.stable_id(f)
        if f["stable_id"] in seen:  # exact-id dupes collapse at parse
            continue
        seen.add(f["stable_id"])
        leads.append(f)

    out = args.out or os.path.join(args.run, "leads.json")
    icp_store._write_json(out, leads)

    dropped_path = os.path.join(args.run, "dropped_rows.csv")
    if dropped:
        with open(dropped_path, "w", newline="", encoding="utf-8") as fh:
            csv.writer(fh).writerows(dropped)

    print(json.dumps({"parsed": len(leads), "dropped": len(dropped),
                      "leads_json": out,
                      "dropped_rows_csv": dropped_path if dropped else None}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
