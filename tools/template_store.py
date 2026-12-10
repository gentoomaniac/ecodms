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


def stored_names():
    """Names of all stored templates."""
    rows = run_sql("SELECT id FROM classify01.userdata WHERE category = :'category';", category=b64(USERDATA_CATEGORY))
    return {base64.b64decode(row[0]).decode() for row in rows}


def load_templates():
    """Return {name: Template} for every stored template."""
    rows = run_sql(
        "SELECT id, convert_from(data, 'UTF8') FROM classify01.userdata WHERE category = :'category' ORDER BY iid;",
        category=b64(USERDATA_CATEGORY),
    )
    templates = {}
    for encoded_name, data in rows:
        name = base64.b64decode(encoded_name).decode()
        try:
            templates[name] = ecodms_template.decode_stored(data.encode())
        except ValueError as error:
            raise ValueError(f"template {name!r} can't be decoded: {error}") from error
    return templates


def write_templates(templates):
    """Insert or overwrite {name: Template}, all in one transaction."""
    variables = {"category": b64(USERDATA_CATEGORY)}
    statements = ["BEGIN;"]
    for number, (name, template) in enumerate(templates.items()):
        variables[f"id{number}"] = b64(name)
        variables[f"data{number}"] = ecodms_template.encode_stored(template).decode()
        statements.append(
            f"""
            UPDATE classify01.userdata SET data = convert_to(:'data{number}', 'UTF8')
                WHERE id = :'id{number}' AND category = :'category';
            INSERT INTO classify01.userdata (id, category, data)
                SELECT :'id{number}', :'category', convert_to(:'data{number}', 'UTF8')
                WHERE NOT EXISTS (SELECT 1 FROM classify01.userdata WHERE id = :'id{number}' AND category = :'category');
            """
        )
    statements.append("COMMIT;")
    run_sql("\n".join(statements), **variables)
