#!/usr/bin/env python3
"""Create a subfolder if it doesn't exist yet.

Usage: create_folder.py [--sql] PARENT_NAME NAME

By default the vendor's REST API v2 creates the folder (POST
/api/v2/folders/parent/<oid>). It listens inside the server container only, on
a port that changes at every start, so the request is made with `podman exec`
and the container's own Python. The API is off unless the server property
`dms.api.enableV2=true` is set (restart needed).

With --sql the same rows are written into the database directly, in one
transaction: no API and no restart needed. Both give the same rows; see
docs/ecodms-db-findings.md.

The folder is looked up by name below PARENT_NAME, so running it twice does
nothing the second time.
"""

import argparse
import json
import subprocess

import folders
from ecodms_db import CONTAINER

# Runs in the container: finds the REST port and posts the folder. The login is
# the test server's default `ecodms`/`ecodms`; change it here for another setup.
API_CALL = r"""
import base64, json, subprocess, sys, urllib.request
parent_oid, body = sys.argv[1], sys.argv[2]
# The REST service is the only Java listener bound to localhost.
sockets = subprocess.run(["ss", "-ltnp"], capture_output=True, text=True).stdout
port = next(line.split()[3].rsplit(":", 1)[1] for line in sockets.splitlines() if "127.0.0.1" in line and '"java"' in line)
request = urllib.request.Request(
    f"http://127.0.0.1:{port}/api/v2/folders/parent/{parent_oid}", data=body.encode(), method="POST",
    headers={"Content-Type": "application/json", "Authorization": "Basic " + base64.b64encode(b"ecodms:ecodms").decode()},
)
print(urllib.request.urlopen(request, timeout=30).read().decode())
"""


def create_subfolder_api(name, parent_oid):
    # mainFolder false makes a subfolder: flag '0' and the subfolder icon.
    body = json.dumps({"foldername": name, "externalKey": "", "buzzwords": "", "mainFolder": False})
    result = subprocess.run(
        ["podman", "exec", CONTAINER, "python3", "-c", API_CALL, parent_oid, body], capture_output=True, text=True
    )
    if result.returncode != 0:
        raise SystemExit(f"REST API call failed (is dms.api.enableV2=true set?):\n{result.stderr.strip()}")
    return json.loads(result.stdout)["data"]["oId"]


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--sql", action="store_true", help="write the rows directly instead of using the REST API")
    parser.add_argument("parent", help="name of the existing parent folder")
    parser.add_argument("name", help="name of the new subfolder")
    args = parser.parse_args()

    parent_oid = folders.find_folder(args.parent)
    if parent_oid is None:
        raise SystemExit(f"parent folder {args.parent!r} doesn't exist")
    existing = folders.find_folder(args.name, parent_oid)
    if existing:
        print(f"folder {args.name!r} exists already: {existing}")
        return
    create = folders.create_subfolder_sql if args.sql else create_subfolder_api
    print(f"created folder {args.name!r}: {create(args.name, parent_oid)}")


if __name__ == "__main__":
    main()
