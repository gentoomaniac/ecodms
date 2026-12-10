"""Read and write classification templates in classify01.userdata."""

import base64

import ecodms_template
from ecodms_db import run_sql

USERDATA_CATEGORY = "classifyTemplate"


def b64(text):
    return base64.b64encode(text.encode()).decode()


def attribute_names():
    """Names of all custom attributes in dynattribute.id order, which is the order of the template slots."""
    return [row[0] for row in run_sql("SELECT name FROM public.dynattribute ORDER BY id;")]


def load_templates():
    """Return {name: Template} for every stored template."""
    rows = run_sql(
        "SELECT id, convert_from(data, 'UTF8') FROM classify01.userdata WHERE category = :'category' ORDER BY iid;",
        category=b64(USERDATA_CATEGORY),
    )
    return {base64.b64decode(name).decode(): ecodms_template.decode_stored(data.encode()) for name, data in rows}


def save_template(name, template, replace=False):
    """Insert the template, or overwrite it if `replace`. Returns "created" or "replaced"."""
    variables = {"id": b64(name), "category": b64(USERDATA_CATEGORY), "data": ecodms_template.encode_stored(template).decode()}
    exists = run_sql("SELECT 1 FROM classify01.userdata WHERE id = :'id' AND category = :'category';", **variables)
    if exists and not replace:
        raise SystemExit(f"template {name!r} exists already, use --replace")
    if exists:
        run_sql(
            "UPDATE classify01.userdata SET data = convert_to(:'data', 'UTF8') WHERE id = :'id' AND category = :'category';",
            **variables,
        )
        return "replaced"
    run_sql(
        "INSERT INTO classify01.userdata (id, category, data) VALUES (:'id', :'category', convert_to(:'data', 'UTF8'));",
        **variables,
    )
    return "created"
