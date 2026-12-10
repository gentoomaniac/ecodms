#!/usr/bin/env python3
"""Bring every stored template up to the current list of custom attributes.

Usage: reencode_templates.py [--dry-run]

A template has one value slot and one flag per custom attribute. Run this
after creating attributes: templates that are shorter get empty slots and
unset flags for the new attributes. Templates that already fit are left alone.
This rewrites templates people made in the client, so use --dry-run first.

Every template is checked before any is written (one that can't be decoded, or
has more slots than there are attributes, stops the run), and all are written
in one transaction.
"""

import argparse

import template_store

CLASSIFICATION_VALUES = 7  # value slots before the custom attributes


def missing_slots(template, attribute_count):
    """How many attribute slots the template lacks; negative if it has too many."""
    return CLASSIFICATION_VALUES + attribute_count - len(template.values)


def pad_to_attributes(template, attribute_count):
    missing = missing_slots(template, attribute_count)
    template.values += [""] * missing
    template.flags += bytes(missing)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--dry-run", action="store_true", help="only print what would change")
    args = parser.parse_args()

    attribute_count = len(template_store.attribute_names())
    try:
        templates = template_store.load_templates()
    except ValueError as error:
        raise SystemExit(error)
    too_long = [name for name, template in templates.items() if missing_slots(template, attribute_count) < 0]
    if too_long:
        raise SystemExit(
            f"templates with more slots than the {attribute_count} attributes (an attribute was deleted?): "
            + ", ".join(repr(name) for name in too_long)
        )

    stale = {name: template for name, template in templates.items() if missing_slots(template, attribute_count) > 0}
    for name, template in stale.items():
        print(f"{'would pad' if args.dry_run else 'padding'} template {name!r}: {len(template.values)} slots -> {CLASSIFICATION_VALUES + attribute_count}")
        pad_to_attributes(template, attribute_count)
    if not stale:
        print("all templates are up to date")
    elif not args.dry_run:
        template_store.write_templates(stale)


if __name__ == "__main__":
    main()
