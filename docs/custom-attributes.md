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
