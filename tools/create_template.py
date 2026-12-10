#!/usr/bin/env python3
"""Insert classification templates described by JSON specs into the database.

Usage: create_template.py [--replace] SPEC.json...

A spec (see tools/templates/) has:

  name       template name
  keywords   all must appear in the document text
  remark     fixed Bemerkung
  folder     name of the folder to file into (create_folder.py); the server
             derives the main folder from it
  date       optional: {"box": [x0, y0, x1, y1], "format": "yyyy-MM-dd"}, the
             built-in Datum read from page 1; without it the server uses the
             day of scanning
  attributes {attribute name: {"box": [x0, y0, x1, y1]} or {"fixed": "text"}};
             boxes are on page 1, in PDF points as printed by
             `pdftotext -bbox`; attributes not listed stay empty

Every template files the document as document type 2 (Faktura) and archives
it without asking. The custom attributes have
to exist (create_attribute.py), and templates made before the newest ones
need reencode_templates.py first.

All specs are checked before anything is written, and all templates are
written in one transaction.
"""

import argparse
import json
import numbers
import uuid
from pathlib import Path

import ecodms_template
import folders
import template_store
from ecodms_template import FormField, Template

DOCUMENT_TYPE_ID = "2"
ROLE = "r_ecodms"
# The date is the 9th classification column. Custom attributes come after the
# 11 fixed columns; a form field names the column it fills by that position.
DATE_KIND = 8
FIRST_CUSTOM_ATTRIBUTE_KIND = 11

# Flags of a GUI-made template, before the per-attribute ones; includes the
# one that makes the server archive documents without asking.
FIXED_FLAGS = bytes.fromhex("0000010000010100010000")

# Exact factor between PDF points and the box coordinates is a guess, see
# docs/template-format.md.
PAGE_IMAGE_HEIGHT = 2500
A4_HEIGHT_POINTS = 841.89


def spec_errors(spec):
    """Return what is wrong with a spec, as a list of messages."""
    errors = [f'missing "{key}"' for key in ("name", "keywords", "remark", "folder", "attributes") if key not in spec]

    def is_box(value):
        return (
            isinstance(value, list)
            and len(value) == 4
            and all(isinstance(number, numbers.Real) and not isinstance(number, bool) for number in value)
        )

    if "keywords" in spec and not (spec["keywords"] and all(isinstance(keyword, str) for keyword in spec["keywords"])):
        errors.append('"keywords" must be a non-empty list of strings')
    if "folder" in spec and not isinstance(spec["folder"], str):
        errors.append('"folder" must be a folder name')
    if "date" in spec:
        date = spec["date"]
        if not isinstance(date, dict) or not is_box(date.get("box")) or not isinstance(date.get("format"), str):
            errors.append('"date" needs a "box" of 4 numbers and a "format" string')
    for name, source in spec.get("attributes", {}).items():
        if not isinstance(source, dict) or sorted(source) not in (["box"], ["fixed"]):
            errors.append(f'attribute {name!r} needs exactly one of "box" or "fixed"')
        elif "box" in source and not is_box(source["box"]):
            errors.append(f"attribute {name!r}: box must be 4 numbers")
        elif "fixed" in source and not isinstance(source["fixed"], str):
            errors.append(f"attribute {name!r}: fixed must be a string")
    return errors


def box_to_field_geometry(x0, y0, x1, y1):
    scale = PAGE_IMAGE_HEIGHT / A4_HEIGHT_POINTS
    return {"width": (x1 - x0) * scale, "height": (y1 - y0) * scale, "x": x0 * scale, "y": y0 * scale}


def new_field_id():
    return "{" + str(uuid.uuid4()) + "}"


def build_template(spec, attribute_names, folder_oid):
    """`attribute_names` are all custom attributes in dynattribute.id order."""
    fields = []
    date_value = ""  # left empty, the server then uses its own
    if "date" in spec:
        date_field = FormField(
            kind=DATE_KIND,
            name="Datum",
            field_id=new_field_id(),
            date_format=spec["date"]["format"],
            options=bytes.fromhex("0000000101"),
            **box_to_field_geometry(*spec["date"]["box"]),
        )
        fields.append(date_field)
        date_value = ecodms_template.form_field_value(date_field.field_id)

    flags = bytearray(FIXED_FLAGS)
    attribute_values = []
    for index, name in enumerate(attribute_names):
        source = spec["attributes"].get(name)
        value = ""
        if source and "box" in source:
            form_field = FormField(
                kind=FIRST_CUSTOM_ATTRIBUTE_KIND + index,
                name=name,
                field_id=new_field_id(),
                **box_to_field_geometry(*source["box"]),
            )
            fields.append(form_field)
            value = ecodms_template.form_field_value(form_field.field_id)
        elif source:
            value = source["fixed"]
        attribute_values.append(value)
        flags.append(int(bool(source)))

    # Only slot 3 decides the folder; the server derives the main folder from it
    # (a template with 9 in slot 0 still archived into main folder 1). Slots 0 and 2
    # are unknown; they get the main folder and the folder, as in GUI-made templates.
    values = [folders.main_folder_oid(folder_oid), spec["remark"], folder_oid, folder_oid, DOCUMENT_TYPE_ID, date_value, ""]
    values += attribute_values
    return Template(
        values=values,
        roles=[ROLE],
        flags=bytes(flags),
        keywords="".join(keyword + "\n" for keyword in spec["keywords"]),
        fields=fields,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("specs", nargs="+", type=Path, help="JSON spec files")
    parser.add_argument("--replace", action="store_true", help="overwrite templates that exist")
    args = parser.parse_args()

    specs = {path: json.loads(path.read_text()) for path in args.specs}
    errors = [f"{path.name}: {error}" for path, spec in specs.items() for error in spec_errors(spec)]
    if errors:
        raise SystemExit("\n".join(errors))

    attribute_names = template_store.attribute_names()
    errors = [
        f"{path.name}: custom attribute {name!r} is missing, run create_attribute.py"
        for path, spec in specs.items()
        for name in spec["attributes"]
        if name not in attribute_names
    ]
    folder_oids = {}
    for path, spec in specs.items():
        folder_oids[path] = folders.find_folder(spec["folder"])
        if folder_oids[path] is None:
            errors.append(f"{path.name}: folder {spec['folder']!r} doesn't exist, run create_folder.py")
    names = [spec["name"] for spec in specs.values()]
    errors += [f"template name {name!r} is used by several specs" for name in set(names) if names.count(name) > 1]
    if not args.replace:
        existing = template_store.stored_names()
        errors += [f"template {name!r} exists already, use --replace" for name in names if name in existing]
    if errors:
        raise SystemExit("\n".join(errors))

    templates = {spec["name"]: build_template(spec, attribute_names, folder_oids[path]) for path, spec in specs.items()}
    template_store.write_templates(templates)
    for name in templates:
        print(f"wrote template {name!r}")


if __name__ == "__main__":
    main()
