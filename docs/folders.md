# Folders (Ordner)

A subfolder was made with the vendor's REST API v2 (see `rest-api.md`) and the
rows it wrote were compared with the main folder made in the client. The
client was not used for subfolders, so what it writes for one is **not
compared**.

## Rows

| Table | Main folder (made in the client) | Subfolder (made by the REST API) |
|---|---|---|
| `classify01.systemordner.oid` | `1` | `<parent oid>.<n>`, e.g. `1.1`, `1.2` (n = highest sibling + 1) |
| `name` | `Electricity` | the name |
| `parentid` | `-1` | the parent's oid |
| `flag` | `M` | `0` |
| `picture` | `5` (id in `classify01.folderpictures`) | `1` |
| `externalkey`, `buzzwords` | empty | empty |
| `deleted` | `0` | `0` |
| `classify01.folderrollen` | `(oid, 'publicFolder')` | `(oid, 'publicFolder')` |

The REST call is `POST /api/v2/folders/parent/<parent oid>` with
`{"foldername": ..., "externalKey": "", "buzzwords": "", "mainFolder": false}`.
With `"mainFolder": true` the API writes flag `M` and icon 5, which is how a
main folder looks. Renaming works with `PUT /api/v2/folders` and the folder's
`oId` in the body (the dot in an oid breaks a path variable); a rename that
sets `mainFolder` to false leaves flag and icon as they were. The API has no
call to delete a folder.

## Tools

`tools/create_folder.py PARENT NAME` creates a subfolder, nothing if it exists
(looked up by name below the parent). It uses the REST API; `--sql` writes the
same rows into the database in one transaction. The API needs the server
property `dms.api.enableV2=true` and a restart; the SQL way needs neither.

What was compared: one folder made by `create_folder.py` (API) and one made with
`--sql` had the same values in every `systemordner` column and in
`folderrollen`; both were removed again. The folders in use were made through
the API (`Fortum`, `Vattenfall Elnät`, and `Göta Energi`, which was created as
a test folder, renamed with `PUT` and then given flag `0` and icon `1` by SQL
because the rename had cleared the flag).

## Folders in a template

Slot 3 of a template holds the folder oid; the server derives the main folder
from it (see `template-format.md`). The template specs name the folder;
`create_template.py` looks the oid up by name.
