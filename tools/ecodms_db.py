"""Run SQL against the PostgreSQL inside the bin/ecodms-server container."""

import subprocess

CONTAINER = "ecodms-server"
PSQL = (
    "PG=$(ls -d /usr/lib/postgresql/*/bin | tail -1); "
    '$PG/psql -h 127.0.0.1 -p 17002 -U ecosims -X -q -A -t -v ON_ERROR_STOP=1 "$@" ecodms'
)


def run_sql(sql, **variables):
    """Run `sql` and return its output rows as lists of columns.

    Values are passed as psql variables; reference them as :'name' in the SQL,
    which quotes them safely.
    """
    variable_args = [arg for name, value in variables.items() for arg in ("-v", f"{name}={value}")]
    command = ["podman", "exec", "-i", "-e", "PGPASSWORD=eco", CONTAINER, "sh", "-c", PSQL, "sh", *variable_args]
    result = subprocess.run(command, input=sql, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"psql failed: {result.stderr.strip()}")
    return [line.split("|") for line in result.stdout.splitlines()]
