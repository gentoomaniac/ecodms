#!/usr/bin/env python3
"""Check classification templates against the running server.

Usage: test_templates.py [--timeout SECONDS] CASES.json...

A case file is a JSON list of cases (see tools/examples/cases.json):

  pdf     path of the document, relative to the case file
  rows    number of classification rows the document should get (default 1,
          one per matching template)
  expect  {column or attribute name: expected value}, one dict for all rows
          or, if there are several rows, a list with one dict per row in
          order. Names are attributes (resolved through public.dynattribute)
          or built-in columns of classify01.klassifizierung such as bemerkung,
          docart, mainfolder, folder, cdate. "Datum" means cdate. For folder and
          mainfolder a folder name is turned into its oid (an oid works too). A value is
          a text, "any" (not empty) or "empty".

Each document is copied into the scan input folder and found again in the
archive by the MD5 checksum of its file, so every case needs its own file.
Documents stay in the archive afterwards. Exit status is 1 if any case
mismatches or times out.
"""

import argparse
import base64
import hashlib
import json
import re
import shutil
import sys
import time
import uuid
from pathlib import Path

import folders
from ecodms_db import run_sql

SCAN_INPUT = Path.home() / ".cache/ecodms-work/server/scaninput"
POLL_SECONDS = 4
# The rows of one document (one per matching template) appear within moments.
SETTLE_SECONDS = 3
SETTLE_LIMIT_SECONDS = 30
COLUMN_ALIASES = {"Datum": "cdate"}
OID_PATTERN = re.compile(r"\d+(\.\d+)*")


def validate_case(case, columns):
    """Return what is wrong with a case, as a list of messages."""
    if not isinstance(case, dict):
        return ["a case must be a JSON object"]
    errors = [f'missing "{key}"' for key in ("pdf", "expect") if key not in case]
    if errors:
        return errors
    rows = case.get("rows", 1)
    if not isinstance(rows, int) or rows < 1:
        errors.append('"rows" must be a positive integer')
        return errors
    expectations = case["expect"] if isinstance(case["expect"], list) else [case["expect"]]
    if isinstance(case["expect"], list) and len(expectations) != rows:
        errors.append(f'"expect" has {len(expectations)} entries for {rows} rows')
    for expect in expectations:
        if not isinstance(expect, dict):
            errors.append('"expect" must be an object or a list of objects')
            continue
        for name, value in expect.items():
            if COLUMN_ALIASES.get(name, name) not in columns:
                errors.append(f"unknown column or attribute {name!r}")
            if not isinstance(value, str):
                errors.append(f"{name!r}: expected value must be a string")
    return errors


def compare(expect, actual, columns):
    """Return [(name, expected, actual, ok)] for every expected value; `columns` maps names to columns."""
    results = []
    for name, expected in expect.items():
        value = str(actual.get(columns[COLUMN_ALIASES.get(name, name)]) or "")
        ok = bool(value) if expected == "any" else not value if expected == "empty" else value == expected
        results.append((name, expected, value, ok))
    return results


def resolve_folder_names(expect, find_folder):
    """Replace folder names in "folder" and "mainfolder" by oids. An oid stays as it is; anything else must be a folder."""
    resolved = {}
    for name, value in expect.items():
        if name in ("folder", "mainfolder") and value not in ("any", "empty") and not OID_PATTERN.fullmatch(value):
            oid = find_folder(value)
            if oid is None:
                raise ValueError(f"folder {value!r} doesn't exist")
            value = oid
        resolved[name] = value
    return resolved


def column_names():
    """Map every attribute name and built-in column of klassifizierung to its column."""
    columns = {row[0]: row[0] for row in run_sql(
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_schema = 'classify01' AND table_name = 'klassifizierung' AND column_name NOT LIKE 'dyn\\_%';"
    )}
    columns.update({name: column for name, column in run_sql("SELECT name, spaltenname FROM public.dynattribute;")})
    return columns


def md5_base64(path):
    return base64.b64encode(hashlib.md5(path.read_bytes()).digest()).decode()


def last_archive_id():
    return int(run_sql("SELECT coalesce(max(id), 0) FROM public.ecosimsarchive_001;")[0][0])


def find_archived_document(checksum, after_id):
    rows = run_sql(
        "SELECT id FROM public.ecosimsarchive_001 WHERE checksum = :'checksum' AND id > :after_id ORDER BY id LIMIT 1;",
        checksum=checksum,
        after_id=after_id,
    )
    return int(rows[0][0]) if rows else None


def classification_rows(document_id):
    """Return the klassifizierung rows of the document as dicts keyed by column, oldest first."""
    # '|' separates the columns of run_sql's output; JSON can escape it.
    rows = run_sql(
        "SELECT replace(row_to_json(k)::text, '|', '\\u007c') FROM classify01.docs d "
        "JOIN classify01.klassifizierung k ON k.kid = d.kid WHERE d.docid = :document_id ORDER BY k.kid;",
        document_id=document_id,
    )
    return [json.loads(row[0]) for row in rows]


def wait_for_stable_rows(document_id):
    """Return the classification rows once two reads in a row give the same number of rows."""
    rows = classification_rows(document_id)
    deadline = time.monotonic() + SETTLE_LIMIT_SECONDS
    while time.monotonic() < deadline:
        time.sleep(SETTLE_SECONDS)
        again = classification_rows(document_id)
        if rows and len(again) == len(rows):
            return again
        rows = again
    return rows


def load_cases(case_files, columns):
    """Read and validate the case files. Returns (cases, errors); each case gets "label", "path" and "checksum"."""
    cases = []
    errors = []
    for case_file in case_files:
        try:
            loaded = json.loads(case_file.read_text())
        except (OSError, ValueError) as error:
            errors.append(f"{case_file.name}: can't read as JSON: {error}")
            continue
        if not isinstance(loaded, list):
            errors.append(f"{case_file.name}: must be a JSON list of cases")
            continue
        for number, case in enumerate(loaded, 1):
            label = f"{case_file.name} case {number}"
            problems = validate_case(case, columns)
            if not problems:
                case["path"] = (case_file.parent / case["pdf"]).resolve()
                if case["path"].is_file():
                    case["checksum"] = md5_base64(case["path"])
                    case["label"] = f"{label} ({case['pdf']})"
                    cases.append(case)
                else:
                    problems.append(f"{case['pdf']} not found")
            errors += [f"{label}: {problem}" for problem in problems]
    return cases, errors


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("case_files", nargs="+", type=Path)
    parser.add_argument("--timeout", type=int, default=240, help="seconds to wait for each document (default 240)")
    args = parser.parse_args()

    columns = column_names()
    cases, errors = load_cases(args.case_files, columns)
    for case in cases:
        try:
            expectations = case["expect"] if isinstance(case["expect"], list) else [case["expect"]]
            resolved = [resolve_folder_names(expect, folders.find_folder) for expect in expectations]
            case["expect"] = resolved if isinstance(case["expect"], list) else resolved[0]
        except ValueError as error:
            errors.append(f"{case['label']}: {error}")
    checksums = [case["checksum"] for case in cases if "checksum" in case]
    if len(set(checksums)) != len(checksums):
        errors.append("two cases use the same file content, they can't be told apart in the archive")
    if errors:
        raise SystemExit("\n".join(errors))

    after_id = last_archive_id()
    for case in cases:
        shutil.copy(case["path"], SCAN_INPUT / f"regtest-{uuid.uuid4().hex[:8]}.pdf")

    deadline = time.monotonic() + args.timeout * len(cases)
    failed = 0
    for case in cases:
        print(f"\n{case['label']}")
        document_id = None
        while document_id is None and time.monotonic() < deadline:
            document_id = find_archived_document(case["checksum"], after_id)
            if document_id is None:
                time.sleep(POLL_SECONDS)
        if document_id is None:
            print(f"  TIMEOUT: {case['label']} was not archived")
            failed += 1
            continue
        actual_rows = wait_for_stable_rows(document_id)
        expected_rows = case.get("rows", 1)
        ok = len(actual_rows) == expected_rows
        print(f"  document {document_id}: {len(actual_rows)} row(s), expected {expected_rows}: {'OK' if ok else 'WRONG'}")
        expectations = case["expect"] if isinstance(case["expect"], list) else [case["expect"]] * len(actual_rows)
        for actual, expect in zip(actual_rows, expectations):
            for name, expected, value, field_ok in compare(expect, actual, columns):
                print(f"  {name:20} {'OK' if field_ok else 'WRONG':6} {value!r}" + ("" if field_ok else f" (expected {expected!r})"))
                ok = ok and field_ok
        failed += not ok

    print(f"\n{len(cases) - failed} of {len(cases)} cases passed")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
