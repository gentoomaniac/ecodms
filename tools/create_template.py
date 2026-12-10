#!/usr/bin/env python3
"""Insert a classification template with one OCR form field into the database.

Usage: create_template.py [--replace] [--box X0,Y0,X1,Y1]

Creates the template "Fortum Test": it matches invoices containing the
keyword "Faktura från Fortum", files them into folder 1 (Electricity) as
document type 2 (Faktura), archives them without asking, and fills the custom
attribute "Kundnummer" (see create_attribute.py) from a box on page 1. The
box is given in PDF points as printed by `pdftotext -bbox`; the default
surrounds the customer number of a Fortum invoice.
"""

import argparse
import base64
import uuid

import ecodms_template
from ecodms_db import run_sql
from ecodms_template import FormField, Template

TEMPLATE_NAME = "Fortum Test"
ATTRIBUTE_NAME = "Kundnummer"
KEYWORDS = ["Faktura från Fortum"]
FOLDER_ID = "1"
DOCUMENT_TYPE_ID = "2"
ROLE = "r_ecodms"
# Custom attributes come after the 11 fixed classification columns; a form
# field names the column it fills by that position.
FIRST_CUSTOM_ATTRIBUTE_KIND = 11
CUSTOMER_NUMBER_BOX = (397.2, 75.5, 434.4, 89.6)

# Flags of a GUI-made template, before the per-attribute ones; includes the
# one that makes the server archive documents without asking.
FIXED_FLAGS = bytes.fromhex("0000010000010100010000")

# Exact factor between PDF points and the box coordinates is a guess, see
# docs/template-format.md.
PAGE_IMAGE_HEIGHT = 2500
A4_HEIGHT_POINTS = 841.89
USERDATA_CATEGORY = "classifyTemplate"


def b64(text):
    return base64.b64encode(text.encode()).decode()


def box_to_field_geometry(x0, y0, x1, y1):
    scale = PAGE_IMAGE_HEIGHT / A4_HEIGHT_POINTS
    return {"width": (x1 - x0) * scale, "height": (y1 - y0) * scale, "x": x0 * scale, "y": y0 * scale}


def build_template(attribute_names, box):
    """`attribute_names` are all custom attributes in dynattribute.id order."""
    field = FormField(
        kind=FIRST_CUSTOM_ATTRIBUTE_KIND + attribute_names.index(ATTRIBUTE_NAME),
        name=ATTRIBUTE_NAME,
        field_id="{" + str(uuid.uuid4()) + "}",
        **box_to_field_geometry(*box),
    )
    values = [
        FOLDER_ID,
        TEMPLATE_NAME,  # Bemerkung
        FOLDER_ID,
        FOLDER_ID,
        DOCUMENT_TYPE_ID,
        "",  # date: left empty, the server then uses its own
        "",
    ]
    flags = bytearray(FIXED_FLAGS)
    for name in attribute_names:
        mapped = name == ATTRIBUTE_NAME
        values.append(ecodms_template.form_field_value(field.field_id) if mapped else "")
        flags.append(int(mapped))
    return Template(
        values=values,
        roles=[ROLE],
        flags=bytes(flags),
        keywords="".join(keyword + "\n" for keyword in KEYWORDS),
        fields=[field],
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--replace", action="store_true", help="overwrite the template if it exists")
    parser.add_argument("--box", default=",".join(map(str, CUSTOMER_NUMBER_BOX)), help="x0,y0,x1,y1 in PDF points")
    args = parser.parse_args()
    box = tuple(float(number) for number in args.box.split(","))

    attributes = [row[0] for row in run_sql("SELECT name FROM public.dynattribute ORDER BY id;")]
    if ATTRIBUTE_NAME not in attributes:
        raise SystemExit(f"custom attribute {ATTRIBUTE_NAME!r} is missing, run create_attribute.py first")
    stored = ecodms_template.encode_stored(build_template(attributes, box)).decode()

    sql_variables = {"id": b64(TEMPLATE_NAME), "category": b64(USERDATA_CATEGORY), "data": stored}
    exists = run_sql("SELECT 1 FROM classify01.userdata WHERE id = :'id' AND category = :'category';", **sql_variables)
    if exists and not args.replace:
        raise SystemExit(f"template {TEMPLATE_NAME!r} exists already, use --replace")
    if exists:
        run_sql(
            "UPDATE classify01.userdata SET data = convert_to(:'data', 'UTF8') WHERE id = :'id' AND category = :'category';",
            **sql_variables,
        )
    else:
        run_sql(
            "INSERT INTO classify01.userdata (id, category, data) VALUES (:'id', :'category', convert_to(:'data', 'UTF8'));",
            **sql_variables,
        )
    print(f"{'replaced' if exists else 'created'} template {TEMPLATE_NAME!r}")


if __name__ == "__main__":
    main()
