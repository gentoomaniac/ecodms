# Custom attributes (Zusatzfelder)

What the desktop client does when a custom attribute is created, and what
`tools/create_attribute.py` repeats (checked by diffing database dumps before
and after creating `Amount` (Numeric) and `test Text` (String) in the GUI):

1. One row in `public.dynattribute`: `name`, `tabelle` = `klassifizierungstemplate`,
   `spaltenname` = `dyn_0_<epoch milliseconds>`, `datatyp` = `String` or
   `Numeric`, and `isunique`, `needindex`, `deleted` all false.
2. One column of that name on `classify01.klassifizierungstemplate`:
   `character varying DEFAULT ''` for String, `numeric` for Numeric.
   `classify01.klassifizierung` and `classify01.vorklassifizierung` inherit
   from that table, so the column appears there too.

No indexes, triggers, views or settings rows are involved.

Templates keep one value slot per attribute, see `template-format.md`.

## Tested with the script-made attributes

- **No restart:** attributes created by `create_attribute.py` while the server
  was running were filled by the next scanned document, from a template that
  was written after them. Neither a server nor a client restart was needed.
- **Ids are not contiguous:** `dynattribute_id_seq` advances on failed or
  deleted inserts (ids 1, 2, 3, then 37 and up). Slot order is the order of
  `id`, so don't assume ids are `1..n`.
- **Templates made before an attribute:** a template with fewer slots than
  there are attributes still matches and fills its own fields correctly (the
  GUI-made "Gota" template, 9 slots, ran against 15 attributes). New
  attributes always get larger ids, so the missing slots are the last ones.
  The client was not tried on such a template.
- **`reencode_templates.py`** appends empty slots and unset flags to every
  stored template, so that none is left in the old shape. It rewrites
  templates made in the client too: run it with `--dry-run` first. It checks
  all templates before writing (a template that can't be decoded, or has more
  slots than there are attributes, stops it) and writes them in one
  transaction.
- **Atomicity:** `create_attribute.py` and `reencode_templates.py` are
  separate database sessions. Between them the stored templates are in the old
  shape, which the test server tolerated. If `reencode_templates.py` fails,
  fix the cause and run it again; it only changes templates that are short.
- **Order of work:** `create_attribute.py`, then `reencode_templates.py`, then
  `create_template.py`.
- **Numeric:** a Numeric attribute (`Amount`) filled from a form field over
  `2 038,43` stored `2`: the value is cut at the first space. Amounts with a
  thousands separator therefore need a String attribute.
