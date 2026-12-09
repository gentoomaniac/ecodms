#!/usr/bin/env python3
"""Create a custom attribute (Zusatzfeld) the way the ecoDMS client does.

Usage: create_attribute.py NAME [String|Numeric]

Adds a public.dynattribute row and a dyn_0_<epoch ms> column. The column goes
on classify01.klassifizierungstemplate, which klassifizierung and
vorklassifizierung inherit from. Does nothing if the name exists already.
"""

import sys
import time

from ecodms_db import run_sql

COLUMN_TYPES = {"String": "character varying DEFAULT ''", "Numeric": "numeric"}


def create_attribute(name, datatype):
    existing = run_sql("SELECT spaltenname, datatyp FROM public.dynattribute WHERE name = :'name';", name=name)
    if existing:
        column, existing_type = existing[0]
        if existing_type != datatype:
            raise SystemExit(f"attribute {name!r} exists as {existing_type}, not {datatype}")
        print(f"attribute {name!r} exists already: {column}")
        return column

    column = f"dyn_0_{time.time_ns() // 1_000_000}"
    # The column name is generated here, so it is safe to put into the DDL.
    run_sql(
        f"""
        BEGIN;
        INSERT INTO public.dynattribute (name, tabelle, spaltenname, datatyp, isunique, needindex, deleted)
            VALUES (:'name', 'klassifizierungstemplate', '{column}', :'datatype', false, false, false);
        ALTER TABLE classify01.klassifizierungstemplate ADD COLUMN {column} {COLUMN_TYPES[datatype]};
        COMMIT;
        """,
        name=name,
        datatype=datatype,
    )
    print(f"created attribute {name!r} ({datatype}): {column}")
    return column


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3) or (len(sys.argv) == 3 and sys.argv[2] not in COLUMN_TYPES):
        raise SystemExit(__doc__)
    create_attribute(sys.argv[1], sys.argv[2] if len(sys.argv) == 3 else "String")
