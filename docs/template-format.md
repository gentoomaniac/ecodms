# ecoDMS classification template format

Reverse engineered from the server image 26.01-04 by diffing templates made in
the desktop client. Code: `tools/ecodms_template.py` (decode/encode, tested by
a byte-exact round trip of a GUI-made template). "Guess" marks anything that is
not verified.

## Where it is stored

`classify01.userdata` has the columns `iid` (serial), `id`, `category`, `data`.
One row per template:

| column     | content                                                         |
|------------|-----------------------------------------------------------------|
| `id`       | base64 of the template name, e.g. `R290YQ==` for `Gota`         |
| `category` | base64 of `classifyTemplate` (`Y2xhc3NpZnlUZW1wbGF0ZQ==`)       |
| `data`     | bytea holding the ASCII of the base64 of the blob below         |

The blob is a Qt `QDataStream`, big-endian. Types: `u32`/`u16` unsigned
integers, `double`, `QString` (u32 byte length, UTF-16BE; length `ffffffff` is
a null string), `QByteArray` (u32 length, bytes), string `QVariant` (u32 `10`,
u8 `0`, then a `QString`).

## Layout

```
u32   head_size            bytes from the next field up to and including flags
u16   0
u32   n_values             n_values x string QVariant
u32   0
u32   n_roles              n_roles x string QVariant
u32   n_flags              n_flags bytes
QByteArray keywords        UTF-8, every keyword followed by "\n"
u32   1, u32 0
u32   form_size            bytes of the page string plus all form fields
QString page               "1"
form fields, each:  u32 size, then the field (below)
QString null, u32 1, u16 0     trailer
```

### Values

`n_values` is 7 + the number of custom attributes (`public.dynattribute` rows
in `id` order; every attribute gets a slot, mapped or not). The first 7, as
seen in a template made for `gotaenergi-2023-05.pdf`:

| # | value                | meaning                                              |
|---|----------------------|------------------------------------------------------|
| 0 | `1`                  | unknown. Not the main folder: a template with `9` here archived into mainfolder `1` all the same. The scripts put the main folder's oid here |
| 1 | `gotaenergi-2023-05.pdf` | Bemerkung (remark); the sample file name         |
| 2 | `1`                  | unknown; scripts set it to the folder, like slot 3 |
| 3 | `1`                  | **folder** (oid, `1.2` for a subfolder). Verified: slots 0, 2, 3 = `9`, `1.2`, `1.3` filed the document into folder `1.3`. The server derives the main folder from the folder (`mainfolder` was `1`) |
| 4 | `2`                  | document type id (Faktura)                           |
| 5 | `2026-12-09`         | date; the creation day in a template without a date field. Left empty, the server files the document under the day it was scanned |
| 6 | empty                | unknown                                              |

Custom attribute slots are empty, or `Attribute<FFFD>{field-id}<FFFD>OCR<FFFD>OCR<FFFD>`
(`<FFFD>` is the character U+FFFD) when the value comes from the form field
with that id. The date slot (5) uses the same string when the date comes from
a form field.

### Flags

`n_flags` is 11 + the number of custom attributes. Fixed part in every sample:
`00 00 01 00 00 01 01 00 01 00 00`. Index 8 is the date column (set in every
sample); the rest of the fixed part is unknown (guess: which columns the
template sets; one of them may be "move to archive", the template archives
documents directly). Each attribute adds `01` if a form field fills it or it
holds a fixed text (verified for both), else `00`.

The date flag (index 8) stays set in the templates made by
`create_template.py` even when there is no Datum box and the date value is
empty; the documents then got the scanning day. So the flag does not mean "the
template reads a date". Guess: it marks the date column as one the template
sets, and an empty value falls back to today.

### Roles

String variants; the sample has `r_ecodms`.

### Form field

```
u32    kind            index of the column the field fills, in the same numbering as the
                       flags: 8 = date ("Datum"), 11 + n = the n-th custom attribute
                       (by dynattribute.id, from 0). Verified: a field with the wrong
                       kind is silently ignored.
QString name           "Datum", or the custom attribute's name (label only, guess)
20 bytes               zeros (unknown)
4 x double             width, height, x, y of the box, see below
11 bytes               QColor (spec 1, alpha, r, g, b, pad): box colour 6969 c6c6 6767
5 bytes                00 00 00 01 01 on the date field, zeros otherwise (unknown)
QString date_format    "yyyy-MM-dd" on the date field, else null
2 bytes                00 01 (unknown)
8 bytes                zeros (unknown)
QString null
QString field_id       "{uuid}", referenced from the values
```

### Coordinate system of the box

Worked out by classifying a second Göta invoice with the GUI-made template and
comparing the text the server extracted with `pdftotext -bbox`:

* order is width, height, x, y (x/y = top-left corner);
* unit is page-image pixels. Taking the page height as 2500 px, the factor is
  `2500 / 841.89` = 2.9695 per PDF point. The factor is a guess. For the boxes
  of the GUI-made template to contain their text it would have to lie between
  2.970 and 2.985, just above 2.9695; still, a box built with 2.9695 extracted
  the right text from a Fortum invoice, so it is good enough with a margin of a
  point or two around the text.

## Using a template

`tools/create_template.py SPEC.json...` builds templates from JSON specs (see
`tools/templates/` and the docstring of the script) and inserts them, or
overwrites them with `--replace`. It checks all specs and names first and
writes all templates in one transaction. `tools/create_attribute.py` has to
run first for the attributes a spec names. The server reads
`classify01.userdata` when it classifies: a template or an attribute added
while the server runs is used by the next scanned document, no restart
(verified).
A scanned PDF that matches several templates (all keywords found in
its OCR text) gets one `classify01.klassifizierung` row per template.

## What the Template Designer shows for script-made templates

Seen by the user in the desktop client on the test server:

- **Wrong sample image.** The designer shows the Göta Energi page for every
  script-made template. A template made in the client keeps its sample
  document as an internal file in `public.ecosimsarchive_internal`; only id 1
  (`gotaenergi-2023-05.pdf`) exists there. Script-made templates have no such
  file, so the designer seems to fall back on that one (guess), and "Testen"
  (test) then runs on the wrong page. Until a real image is set with "Replace
  image" in the designer, don't trust its test or its boxes.
- **Missing attributes.** The designer listed only `Kundnummer` and none of the
  seven attributes made by `create_attribute.py`, although their
  `public.dynattribute` rows look like `Kundnummer`'s. Guess: the client (or the
  ConnectionsManager) reads the attribute list when it starts, and it was
  started before the attributes were made. A full restart of both was not
  tried. **Don't click OK in the designer in that state:** it may save the
  template without the attributes it doesn't know (guess).

