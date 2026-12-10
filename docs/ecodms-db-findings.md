# ecoDMS 26.01: database findings for writing attributes and templates

Handover notes for an agent working on its own. Goal of the project: analyse
sample documents (invoices), generate ecoDMS **classification templates**
("Klassifizierungsvorlagen", made in the client's *Vorlagen Designer*) and
**custom attributes** from them, and write both straight into the ecoDMS
database as a one-off import. Neither the REST API nor the web client can create
templates; the web client can only list and apply them (`GET v2/templates`,
`v2/documents/templates/{id}`).

Everything below was observed on a fresh test server (build 26.01-04) by
creating objects in the desktop client and comparing database dumps from before
and after. **Confirmed** means seen in the data; **guess** means inferred and
not yet proven.

## 1. Test setup

| What | Where |
|---|---|
| Server | Official image `docker.io/ecodms/ecodms:26.01-04` (Ubuntu 24.04 inside), run by `bin/ecodms-server` in this repo. Host ports: `17001` (client connections), `17004` (REST API, container port 8080), `17005` (web client, container port 8180; not running, needs switching on in Settings) |
| Server data | `/srv/data` in the container, kept on the host under `~/.cache/ecodms-work/server/` |
| Desktop client | Qt5, `ecodmsclient` from the vendor's apt repository `https://www.ecodms.de/ecodms_260164/noble` (no signing key, the vendor's own image uses `[trusted=yes]`). Run by `bin/ecodms-client`, see that script for the quirks |
| PostgreSQL | Inside the server container: host `127.0.0.1`, port `17002`, user `ecosims`, password `eco`, database `ecodms`. Use the PostgreSQL binaries under `/usr/lib/postgresql/<version>/bin` |
| Logs | `podman logs ecodms-server`, `/srv/data/log/dms_server.log` |

Example:

```sh
podman exec -i -e PGPASSWORD=eco ecodms-server sh -c \
  'PG=$(ls -d /usr/lib/postgresql/*/bin | tail -1); $PG/psql -h 127.0.0.1 -p 17002 -U ecosims ecodms' < query.sql
```

To find what a GUI action writes: `pg_dump --data-only --inserts` before and
after, then diff the sorted `INSERT` lines. Ignore the noise tables `act_*`
(workflow engine), `open_sessions`, `users` (last login), `clinfo` and
`ecosimsarchivehistory`.

### Users and rights

| User | Roles | Notes |
|---|---|---|
| `ecoSIMSAdmin` | `ecoSIMSADMIN` only | Admin for settings. **No inbox, cannot classify or edit templates.** Default password `ecoSIMSAdmin`, has to be changed at first login |
| `ecodms` | `ecoICELogon` (inbox), `ecoSIMSCLASSIFY`, `ecoSIMSTEMPLATES` (templates), `ecoSIMSADMIN`, `ecoSIMSWEBCLIENT`, `r_ecodms`, … | The user to work with. Default password `ecodms`, has to be changed at first login |
| `scanner`, `ecoWORKZ` | | System users |

Users are in `public.users` (`obj_id`, `userid`, …), roles in `public.roles`
(`role_obj_id`, `name`) and the link in `public.user_roles` (`userid` →
`users.obj_id`, `roleid` → `roles.role_obj_id`).

## 2. Database layout (the parts that matter)

Schemas: `public` (system, users, archive files, attribute definitions) and
`classify01` (classification data of the archive).

| Table | Content |
|---|---|
| `classify01.systemordner` | Folders: `oid` (varchar id, e.g. `'1'`), `name`, `picture`, `flag` (`'M'` = main folder), `externalkey`, `parentid` (`'-1'` for a top level folder), `deleted`, `buzzwords` |
| `classify01.folderrollen` | Folder rights: (`oid`, `rolle`), e.g. `('1', 'publicFolder')` |
| `classify01.documentenart` | Document types: `daid`, `name`, `extkey`, `flags`, `picture` (PNG icon, bytea), `fdate`, `trashed`. `daid 0` = "nicht zugeordnet" |
| `classify01.status` | 1 = Zu Bearbeiten, 2 = Wiedervorlage, 3 = Erledigt |
| `classify01.klassifizierungstemplate` | **Parent table** of the classification rows: `kid`, `docid`, `mainfolder`, `folder`, `bemerkung`, `status`, `revision`, `docart`, `ctimestamp`, `cdate`, `changeid`, `defdate`, `docs_id`, plus one column per custom attribute. Holds no rows itself |
| `classify01.klassifizierung` | `INHERITS klassifizierungstemplate`: one row per document revision. `changeid` is the user, or `ScanInput` when the server archived the document automatically |
| `classify01.vorklassifizierung` | `INHERITS klassifizierungstemplate` (plus `pid`): pre-classification |
| `classify01.docs` | Document ↔ classification link (`docid`, `kid`, `archiv`, `trashed`) |
| `classify01.docrollen`, `docrollen_hist` | Rights per document |
| `public.ecosimsarchive_internal`, `public.ecosimsarchive_001` | Archived files (both inherit from `public.archive_template`) |
| `public.dynattribute` | Custom attribute definitions, see section 3 |
| `classify01.userdata` | Key/value store for settings, **and the templates**, see section 4 |

Despite its name, `classify01.klassifizierungstemplate` is not where templates
are stored; it's the parent table of the classification rows.

## 3. Custom attributes (confirmed)

Creating an attribute in *Settings* in the client wrote:

1. One row in `public.dynattribute`:

   ```sql
   -- (id, name, tabelle, spaltenname, datatyp, isunique, needindex, deleted)
   (1, 'Amount',    'klassifizierungstemplate', 'dyn_0_1796858630493', 'Numeric', false, false, false)
   (2, 'test Text', 'klassifizierungstemplate', 'dyn_0_1796859425111', 'String',  false, false, false)
   ```

   - `spaltenname` is `dyn_0_` plus the creation time in epoch milliseconds (guess, but the values match the time of creation). What the `0` means is unknown.
   - `id` comes from the sequence `public.dynattribute_id_seq`.
   - `name` and `spaltenname` are each `UNIQUE`.
   - Only the types `Numeric` and `String` have been seen so far.

2. A column of that name on `classify01.klassifizierungstemplate`:
   - `Numeric` → `numeric` (no default)
   - `String` → `character varying DEFAULT ''`

   Because `klassifizierung` and `vorklassifizierung` inherit from that table,
   the column then appears in all three. So one `ALTER TABLE` on the parent is
   enough:

   ```sql
   ALTER TABLE classify01.klassifizierungstemplate ADD COLUMN dyn_0_<ms> character varying DEFAULT '';
   ```

   The schema dump shows no views, triggers or indexes for these columns.

3. Related: the table `dynwerteliste` (value lists) has a foreign key to
   `dynattribute(id)`. It wasn't used in our tests, but an importer writing
   attributes should know it exists.

**Open:**
- whether the server or client caches the attribute list, so that new attributes only show up after a restart or reload
- whether the Settings dialog writes anything else, e.g. a `userdata` row

A script-made attribute should be compared with a GUI-made one.

## 4. Templates

### Where they are stored (confirmed)

One row per template in `classify01.userdata`:

| Column | Value |
|---|---|
| `iid` | Row id |
| `id` | base64 of the template **name**, e.g. `R290YQ==` = `Gota` |
| `category` | base64 of `classifyTemplate`, i.e. `Y2xhc3NpZnlUZW1wbGF0ZQ==` |
| `data` (bytea) | The bytes of a **base64 text**, which decodes to a **Qt `QDataStream` blob** (big-endian) |

Everything belonging to the template is in that one blob: classification
values, rights, keywords and form fields (marked areas).

- **No page image:** the blob stores no image of the sample page, even with "Form Template" ticked.
- **Other tables stay unchanged:** the tables `klassifizierungstemplate` and `archive_template` stay empty when a template is saved.
- **Other `classify01.userdata` rows:** the other rows in this table are settings. Their `id` and `category` are also base64, except a plain `patchlevel` row.

### What a template does (from the vendor manual, 24.01, chapter 11)

- **Keywords ("Schlagwörter"):**
  - all of them must appear verbatim in the document text (AND, case-sensitive in practice)
  - write them without commas, one per line
  - special lines: `REGEX:<pattern>`, `!REGEX:<pattern>` (must not match) and `BAR:<barcode>` (barcodes, scan input only)
- **Logos don't count:** text in logos is not part of the text layer. "GÖTA ENERGI" in the logo didn't match, "Göta Energi AB" from the text did.
- **Simple template vs form template:**
  - a *simple template* matches by keywords only
  - a *form template* ("Formular Vorlage") also has form fields: coloured boxes on the page, whose text is read into a classification attribute
  - a form field can have a date format (e.g. `yyyy-MM-dd`) or a regex, "search on last page" and a "page shift"
  - "Header/Footer recognition" (optional) also compares the top and bottom 10–20 % of the page
- **Automatic archiving:** "automatically move to archive if detected" only works for documents that arrive through the **scan input folder** (`/srv/scaninput`).
  - Documents that match a template with this option are archived without any user action (`changeid = 'ScanInput'`).
  - Documents without a match go to the inbox.
- **Attributes a template sets:** only the classification attributes that are switched on in the template.
  - Their values are either fixed (copied literally, e.g. the Bemerkung or a date) or read from a form field.

**Confirmed end to end:** a second Göta Energi invoice dropped into the scan
folder was archived automatically, with folder and document type from the
template. Its fixed values (Bemerkung, date) were copied literally.

### Writing them by script (confirmed end to end)

The format is now fully decoded and documented in
[template-format.md](template-format.md), and attributes in
[custom-attributes.md](custom-attributes.md). Tools in `tools/`:

- `ecodms_template.py`: decoder and encoder. It round-trips the GUI-made "Gota" template byte for byte, and unit tests check that (`python3 -m unittest` in `tools/`).
- `create_attribute.py`: creates a custom attribute like the Settings dialog does. It's idempotent by name.
- `create_template.py`: builds templates from JSON specs and inserts them.

Proof: the scripts created the attribute `Kundnummer` and the template
`Fortum Test` (since replaced by the spec-driven templates in `tools/templates/`). Its keyword is `Faktura från Fortum`, and it has one OCR field
over the customer number. A Fortum invoice dropped into the scan folder was then
archived automatically, with `Kundnummer` = `1234567`.

Facts learned on the way, which correct or extend the notes below:

- **Attribute slots:** a template has one value slot and one flag per custom attribute, in `dynattribute.id` order. Adding an attribute changes the shape of every template, so create the attributes first and build the templates after.
- **Field kind:** a form field's `kind` is the index of the column it fills. The date is 8, and custom attribute n is 11 + n. A wrong `kind` is silently ignored.
- **Box geometry:** boxes are stored as width, height, x, y in pixels of the rendered page image, about 2500 / 841.89 ≈ 2.97 px per PDF point. That factor was fitted to the samples, so leave 1–2 points of margin.
- **Keywords:** each keyword ends with a newline.
- **Several matches:** a document that matches several templates gets one `klassifizierung` row per template. Keywords therefore have to be specific.
- **No restart:** a template or an attribute added while the server runs is used by the next scan.
- **Still guesses:**
  - what value slots 0 and 2 do (slot 3 is the folder and the main folder follows from it, see `template-format.md`)
  - a few flag and option bytes
- **Numeric attributes:** in a scripted template a Numeric attribute stores only the text up to the first space (`1 234,56` gives 1), see `custom-attributes.md`.
- **Untested:** multi-page templates.
- **Templates for the invoice kinds:** see `invoice-analysis.md`; they are generated from `tools/templates/*.json`.

### Blob format, first observations (superseded by template-format.md)

Source: the GUI-made template "Gota", in four versions.
- First save: no keywords, 230 bytes.
- With keywords: 245 and 248 bytes.
- With form fields for Datum and `test Text`: 881 bytes.

Observations on the 881-byte version. The value in the database is 1176
base64 characters; decode it with `base64 -d` to get the 881-byte blob.

- **Header:** a `uint32` (`0x1a1` = 417; it was `0xbd` in the first version). It gives the number of bytes from right after itself up to the keyword length field, so 4 + 417 = 421 is the keyword field's offset. Then `00 00`, then a `uint32` count of classification entries (9; it was 7).
- **Classification entries:** each is a `QVariant` of type `QString`. That is a `uint32` type `0x0000000a`, a null flag byte `00`, then a `QString`, which is a `uint32` byte length followed by UTF-16BE text. All 9 entries:

  | # | Value | Meaning |
  |---|---|---|
  | 0 | `"1"` | unknown (status?) |
  | 1 | `"gotaenergi-2023-05.pdf"` | Bemerkung |
  | 2 | `"1"` | folder or main folder (Electricity = 1) |
  | 3 | `"1"` | folder or main folder |
  | 4 | `"2"` | document type (Faktura = 2) |
  | 5 | `Attribute�{f280da1b-9096-4eca-98ff-3aeed2055e10}�OCR�OCR�` | placeholder for the **Datum** form field |
  | 6 | `""` | unknown, possibly an unset attribute |
  | 7 | `""` | unknown, possibly an unset attribute |
  | 8 | `Attribute�{bf22be52-a9ba-4211-b410-9c132eba5084}�OCR�OCR�` | placeholder for the **test Text** form field |

  - **Confirmed:** an attribute read from a form field holds the placeholder `Attribute`, `{field GUID}`, `OCR`, `OCR`, separated and ended by U+FFFD. The GUID matches the GUID stored with the form field further down. Entry 5 links to the `Datum` field and entry 8 to the `test Text` field.
  - **Guess:** which column each entry belongs to (by position), and what entries 0, 6 and 7 are. In the first version (no form fields), the date entry was the fixed value `"2026-12-09"`.
- **Rights:** byte for byte `00000000 00000001 0000000a 00 00000010` followed by `r_ecodms` in UTF-16BE. That looks like a count of 1 and then one QVariant string. Around it are flag bytes, which probably include auto-archive and header/footer: guess.
- **Keywords:** a **UTF-8 `QByteArray`** at offset 421: `uint32` length (`0x18` = 24), then `"Göta Energi AB\nFAKTURA\n"`. The very first version had `"Göta"` there.
- **Form fields:** the framing is **not decoded**. After the keywords come the bytes `00000001 00000000 0000019a 00000002 0031 000000cc 00000008 …`. The `0x19a`, `0xcc` and `0x08` values look like section or length fields; the leading `00000001` and `00000000` are not explained. The blob contains exactly two named fields, `Datum` and `test Text`. Seen inside each field:
  - the attribute name
  - four `double`s, probably the box rectangle (x, y, w, h). Their unit (points, pixels or relative) is **not known yet**.
  - colour bytes such as `ff ff 69 69 c6 c6 67 67`, probably a `QColor`
  - for Datum, the format string `yyyy-MM-dd`
  - the field's `{GUID}`, which links it to the placeholder entry above
  - `ffffffff` markers (null `QString`s)
- **Field GUIDs:** they don't appear anywhere else in the database.

These next steps are all done: the decoder and encoder exist, the box units
are known, and the end-to-end proof passed (see "Writing them by script"
above). Note one correction: the four doubles are width, height, x, y in page
pixels, not x, y, w, h.

The full stored value of the "Gota" template (the base64 text that sits in
`userdata.data`), for offline decoding:

```
AAABoQAAAAAACQAAAAoAAAAAAgAxAAAACgAAAAAsAGcAbwB0AGEAZQBuAGUAcgBnAGkALQAyADAAMgAzAC0AMAA1AC4AcABkAGYAAAAKAAAAAAIAMQAAAAoAAAAAAgAxAAAACgAAAAACADIAAAAKAAAAAHIAQQB0AHQAcgBpAGIAdQB0AGX//QB7AGYAMgA4ADAAZABhADEAYgAtADkAMAA5ADYALQA0AGUAYwBhAC0AOQA4AGYAZgAtADMAYQBlAGUAZAAyADAANQA1AGUAMQAwAH3//QBPAEMAUv/9AE8AQwBS//0AAAAKAAAAAAAAAAAKAAAAAAAAAAAKAAAAAHIAQQB0AHQAcgBpAGIAdQB0AGX//QB7AGIAZgAyADIAYgBlADUAMgAtAGEAOQBiAGEALQA0ADIAMQAxAC0AYgA0ADEAMAAtADkAYwAxADMAMgBlAGIAYQA1ADAAOAA0AH3//QBPAEMAUv/9AE8AQwBS//0AAAAAAAAAAQAAAAoAAAAAEAByAF8AZQBjAG8AZABtAHMAAAANAAABAAABAQABAAAAAQAAABhHw7Z0YSBFbmVyZ2kgQUIKRkFLVFVSQQoAAAABAAAAAAAAAZoAAAACADEAAADMAAAACAAAAAoARABhAHQAdQBtAAAAAAAAAAAAAAAAAAAAAAAAAABAZkQzgI2xDEBITIXxEd1AQG7kqQsjnlpAmDWSaAktgAH//2lpxsZnZwAAAAAAAQEAAAAUAHkAeQB5AHkALQBNAE0ALQBkAGQAAQAAAAAAAAAA/////wAAAEwAewBmADIAOAAwAGQAYQAxAGIALQA5ADAAOQA2AC0ANABlAGMAYQAtADkAOABmAGYALQAzAGEAZQBlAGQAMgAwADUANQBlADEAMAB9AAAAwAAAAAwAAAASAHQAZQBzAHQAIABUAGUAeAB0AAAAAAAAAAAAAAAAAAAAAAAAAABAZt2hDY4aSEBFCzNjwc3AQJd1P5pvvc1AmEkawq45iAH//2lpxsZnZwAAAAAAAAD/////AAEAAAAAAAAAAP////8AAABMAHsAYgBmADIAMgBiAGUANQAyAC0AYQA5AGIAYQAtADQAMgAxADEALQBiADQAMQAwAC0AOQBjADEAMwAyAGUAYgBhADUAMAA4ADQAff////8AAAABAAA=
```

What that template was set up as:
- Name: `Gota`
- Keywords: `Göta Energi AB` and `FAKTURA`
- Classification: Bemerkung `gotaenergi-2023-05.pdf`, folder `1` (Electricity), document type `2` (Faktura)
- Datum: read from a form field with format `yyyy-MM-dd`
- One form field mapped to the custom attribute `test Text` (String, `dyn_0_1796859425111`). The user also tried a field for `Amount` (Numeric, `dyn_0_1796858630493`), but it didn't work and isn't in the stored blob ("Amount" doesn't occur in it).
- Auto-archive on, rights for `ecoDMS (ecodms)`
- Sample page: page 1 of a two-page Göta Energi invoice. On it, the Fakturadatum value `2022-03-05` is at the top right, and the amount `1 234,00` is the Fakturabelopp in the yellow bar. Which box was put around which text in the GUI wasn't recorded exactly.

## 5. What is encrypted

Checked on the test server, and confirmed by the vendor manual (24.01, chapter
35: "Die archivierten Dateien und Dokumente werden sicher verschlüsselt in
Containern … aufbewahrt"):

| Data | Stored | Readable? |
|---|---|---|
| Archived files (PDFs, originals) | In container files under `/srv/data/data/<uuid>`, filled up to about 500 MB each (manual; 18 MB on the test server), not in the database | **No, encrypted.** No PDF markers; the payload blocks are near-random (7.8–8.0 bits/byte), zero-padded at start and end. The OCR store under `/srv/data/ocr/` starts with the same 16-byte header, so probably the same container format (guess) |
| File references | `public.ecosimsarchive_001.data` / `ecosimsarchive_internal.data`, 188 bytes each | Base64 of `CTN:<token>`. The token is opaque, probably an encrypted pointer into the containers (guess) |
| User passwords | `public.users.passwort` (16 bytes, base64) | No: hashed or encrypted |
| Client info | `public.clinfo` (connectionid, info, lastchangedat) | Seen in an earlier dump as base64 blobs that didn't decode to readable text; empty now (guess: rows exist only while clients are connected). Content unknown (guess: per-connection client info) |
| Client connection profiles | `~/.config/applord gmbh/ecoDMS - Profilemanager.conf` on the client (`isEnc=true`) | No |
| Client ↔ server traffic | Port 17001 | TLS encrypted (manual, chapter on the server) |
| **Classifications, folders, document types, custom attributes, templates, settings** | PostgreSQL tables (`classify01.*`, `public.dynattribute`, `classify01.userdata`) | **Yes, plain.** Templates are only base64 encoded, not encrypted; we read and wrote them, and the server used them |

**What this means:**
- **No effect on writing templates:** the encryption doesn't affect writing
  attributes and templates.
- **Restoring files:** the archived files can't be read or restored from the
  disk outside ecoDMS. Only an ecoDMS backup, or a copy of the whole data folder
  together with the database, brings them back. A database dump alone never
  does.
- **The PostgreSQL password** in the Docker image is the fixed `eco`, and the
  database is only reachable inside the container.

## 6. Practical notes

- **Scan input folder:** PDFs copied to `/srv/scaninput` are picked up within about 30 s, split at separator pages, OCR'd and matched against templates. Logging goes to stderr with the `ERROR:` prefix even when nothing is wrong.
- **Inbox:** a matched template with auto-archive files the document directly. Otherwise the document waits for the inbox of a user with `ecoICELogon`.
  - Before such a user had connected, a scanned file stayed in `/srv/data/workdir/tiffsplit/`.
- **Regex for amounts in form fields:** `\w` doesn't match the space in Swedish amounts like `1 234,56`. Use `\d{1,3}(?:\s?\d{3})*,\d\d` instead.
- **Numeric attributes:** a `Numeric` custom attribute didn't take the text value. An OCR text (`String`) field worked.
- **Restoring:**
  - The database can be backed up with `pg_dump -Fc` (see above).
  - The archived files themselves live under `/srv/data`, outside the database. A database-only restore therefore loses the files of documents added after the backup.
- **Vendor manual:** the 24.01 user manual (German) is at
  `https://downloadarchive.ecodms.de/ecoDMS/2401-02-ecoDMS-Burns/handbuecher-DE/handbuch_ecodms_de_2401_2.pdf`.
  - Chapter 6.3: document types
  - Chapter 6.7: folders
  - Chapter 9: inbox and scan input
  - Chapter 11: templates; 11.3 is form templates
