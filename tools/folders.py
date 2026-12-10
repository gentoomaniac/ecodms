"""Look up and create folders (classify01.systemordner)."""

from ecodms_db import run_sql

SUBFOLDER_ICON = 1  # classify01.folderpictures id the REST API gives subfolders
FOLDER_RIGHT = "publicFolder"


def find_folder(name, parent_oid=None):
    """Return the oid of the folder called `name` (below `parent_oid` if given), or None. Stops if ambiguous."""
    parent_clause = "AND parentid = :'parent_oid'" if parent_oid else ""
    rows = run_sql(
        f"SELECT oid FROM classify01.systemordner WHERE name = :'name' AND deleted = 0 {parent_clause} ORDER BY oid;",
        name=name,
        parent_oid=parent_oid or "",
    )
    if len(rows) > 1:
        raise SystemExit(f"several folders are called {name!r}: {', '.join(row[0] for row in rows)}")
    return rows[0][0] if rows else None


def main_folder_oid(oid):
    """Top-level folder of a folder oid: '1.2' belongs to '1'."""
    return oid.split(".")[0]


def create_subfolder_sql(name, parent_oid):
    """Write the rows the REST API writes for a subfolder (oid '<parent>.<n>'). Returns the new oid."""
    rows = run_sql(
        """
        WITH new_folder AS (
            INSERT INTO classify01.systemordner (oid, name, picture, flag, externalkey, parentid, deleted, buzzwords)
                SELECT :'parent_oid' || '.' || (coalesce(max(substring(oid from '[^.]*$')::int), 0) + 1),
                       :'name', :icon, '0', '', :'parent_oid', 0, ''
                FROM classify01.systemordner WHERE parentid = :'parent_oid'
                RETURNING oid)
        INSERT INTO classify01.folderrollen (oid, rolle) SELECT oid, :'right' FROM new_folder RETURNING oid;
        """,
        name=name,
        parent_oid=parent_oid,
        icon=SUBFOLDER_ICON,
        right=FOLDER_RIGHT,
    )
    return rows[0][0]
