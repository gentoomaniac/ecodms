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
| 0 | `1`                  | guess: folder (main folder), or something related    |
| 1 | `gotaenergi-2023-05.pdf` | Bemerkung (remark); the sample file name         |
| 2 | `1`                  | guess: folder                                        |
| 3 | `1`                  | unknown, the Electricity folder id again             |
| 4 | `2`                  | document type id (Faktura)                           |
| 5 | `2026-12-09`         | date; the creation day in a template without a date field |
| 6 | empty                | unknown                                              |

Custom attribute slots are empty, or `rAttribute<FFFD>{field-id}<FFFD>OCR<FFFD>OCR<FFFD>`
(`<FFFD>` is the character U+FFFD) when the value comes from the form field
with that id. The date slot (5) uses the same string when the date comes from
a form field.

### Flags

`n_flags` is 11 + the number of custom attributes. Fixed part in every sample:
`00 00 01 00 00 01 01 00 01 00 00` (meaning unknown). Each attribute adds
`01` if a form field fills it, else `00`.

### Roles

String variants; the sample has `r_ecodms`.

### Form field

```
u32    kind            8 = date field "Datum", 12 = custom text attribute (guess: other
                       attribute types have other numbers; only String was seen)
QString name           "Datum", or the custom attribute's name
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
* unit is page-image pixels. With the page height taken as 2500 px the factor
  is `2500 / 841.89` = 2.969 per PDF point (from page 1 of an A4 invoice;
  measured 2.96 to 2.97 on y, 2.8 to 2.9 on x, so the exact factor is a
  guess).
