# The REST API v2 on the test server

Found by reading the class files of `ecoDMSApiRestService.war` inside the
server container, and by trying it.

## Switching it on and reaching it

- **Off by default.** Every `/api/v2/...` call answers `500 Access denied`
  until the server property `dms.api.enableV2=true` is set. Setting it:
  append the line to `/opt/ecodms/ecodmsserver/ecodms.properties` in the
  container and restart the container. The file is in the container's layer:
  it survives `podman restart`, but not `bin/ecodms-server down` and `up`.
  (`podman restart` waits 10 s and then kills the server, as it ignores
  SIGTERM.)
- **Where it listens.** The service runs in an internal Jetty on
  `127.0.0.1:<random port>` inside the container (the port changes at every
  start; find it with `ss -ltn`). Host port 17004 (container 8080) did not
  answer `/api/v2/...` (404). So calls are made from inside the container,
  with its own `python3` (there is no `curl`, `wget` exists).
- **Login.** HTTP Basic with user `ecodms` worked for every call tried, no
  session or `connect` call needed.
- **Format.** JSON; answers look like
  `{"statusCode": 200, "statusMessage": ..., "data": ...}`.

## Calls tried

| Call | Result |
|---|---|
| `GET /api/v2/folders` | the folders, with `oId` |
| `POST /api/v2/folders/parent/{oid}` | creates a subfolder, see `folders.md` |
| `PUT /api/v2/folders` (body with `oId`) | edits a folder |
| `GET /api/v2/documents/templates/{docId}` | the templates whose keywords match the archived document, with the classification each would set (folder, values) |
| `GET /api/v2/documents/{docId}/classifications` | the document's classification: `docId`, `clDocId` (= `classify01.docs.id`) and `classifyAttributes` keyed by column name |
| `POST /api/v2/documents/classify` | re-classifies an archived document, see below |
| `DELETE /api/v2/documents/{clDocId}` | moves a document to the trash, see below |
| `PUT /api/v2/documents/{clDocId}/restore` | takes it out of the trash again |

The helper `tools/create_folder.py` shows how a call is made from the host.

## Re-classifying an archived document

Tried on one archived Göta Energi invoice (docId 48, filed in folder `1` by the
old template). `GET /documents/templates/48` returned the "Gota" template with
folder `1.1`. A `POST /api/v2/documents/classify` with the body from
`GET /documents/48/classifications` (`docId`, `clDocId`, `archiveName`,
`classifyAttributes`, `editRoles`, `readRoles`), with `folder` changed to `1.1`
and `mainfolder` to `1`, answered `201 "Document classified."`. The database
then showed one row for the document: `mainfolder 1`, `folder 1.1`, revision
`1.1` (was `1.0`), `changeid` `ecoDMS` (was `ScanInput`). So a document can be
moved to a new folder with the vendor's API, as a new revision.

`classify` takes the values to set; it does not run a template itself. The
"apply a template to existing documents" calls named `classifyExistingWithTemplate`
in the class files were not found as a route; the way that works is: read the
values the template would set with `GET /documents/templates/{docId}`, then post
them. Note that the template match shows `mainfolder` `-1`; the value to post is
the top-level folder.

## Trash

`DELETE /api/v2/documents/{clDocId}` answered "Document moved to trash" and set
`classify01.docs.trashed` to true. **The number is the `clDocId`
(`classify01.docs.id`), not the `docId`.** The archived file and the rows stay;
nothing is removed. The restore call undid it. A call to empty the trash or
delete for good (the class has `removeFromTrash` and `empty`) was not found:
`DELETE`, `POST` and `PUT` on `/documents/{docId}/{clDocId}`, `/documents/trash`
and similar paths all answered 405 or 400. Trashed documents are therefore not
a clean way to remove test documents. Test documents were not deleted.
