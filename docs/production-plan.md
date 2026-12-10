# Plan: adding templates to a production ecoDMS

How the scripted process from this repo could be used to add custom attributes
and classification templates to a production ecoDMS database, what can go
wrong, and how to make it safe.

**Status:** a plan. Everything so far has only been tested on the throwaway test
server in this repo (build 26.01-04). Nothing here has been run against a
production system.

## 1. It is less harmless than it looks

It seems as if we only add rows. In fact the import changes more than that:

| What the import does | Why it matters |
|---|---|
| **Changes the database structure.** Each new custom attribute adds a column (`ALTER TABLE classify01.klassifizierungstemplate ADD COLUMN …`). Through table inheritance, the column also appears on `klassifizierung` (all documents) and `vorklassifizierung`. | A schema change on the table that holds every document's classification. It briefly needs an exclusive lock on these tables, so it waits for, or blocks, users who are working. On PostgreSQL 11 or newer, adding a column with a constant default doesn't rewrite the table, so it's quick once it gets the lock. |
| **Changes existing templates.** Every template has one slot per custom attribute (see [template-format.md](template-format.md)). After adding attributes, all existing templates (including the ones users made in the client) must be rewritten to the new shape. | We overwrite data we didn't create. A bug in the encoder could damage templates people rely on. |
| **Archives documents automatically.** Templates with "automatically move to archive" archive matching scans without anyone looking at them. | A wrong keyword or field box files documents in the wrong folder, with wrong values, or files one document several times when it matches several templates. Archived documents get revisions and history entries. Cleaning up is manual work, and retention rules may forbid deleting documents. |
| **Bypasses the application.** The server and client may cache attributes or templates. ecoDMS may keep other bookkeeping we haven't seen. | Whether a new attribute needs a server restart is untested. Something may only break later, for example at the next ecoDMS update. |
| **Depends on an undocumented format.** The template blob and table layout were worked out by comparing database dumps. | A future ecoDMS version can change them without notice. The vendor won't support problems caused by direct database writes. |

## 2. Differences between installations

The test server's values can't be copied to production:

- **IDs:** folders (`classify01.systemordner.oid`), document types
  (`classify01.documentenart.daid`) and roles (e.g. `r_ecodms`) have different
  IDs and names. The generator must look them up by name in the target database
  and stop if one is missing.
- **Existing attributes:** the existing custom attributes and their order
  (`public.dynattribute.id`) decide the slot layout of every template.
- **Names:** template names (`classify01.userdata`) and attribute names must not
  clash with what's there.
- **Version:** the ecoDMS version must match the one the format was worked out
  on. Check the `patchlevel` row in `classify01.userdata`; it was `26013` on the
  test server. On a different version, repeat the format checks first.
- **Text recognition:** production scans may be images that are OCR'd, not PDFs
  with a text layer. Keywords and box positions must work on the OCR text.

## 3. Backups (mandatory)

Take both of these before any change, and check that they can be restored:

1. **ecoDMS's own backup** (OneClick Backup in the client, or
   `ecoDMSBackupConsole`). It contains the database *and* the archived files.
   This is the backup to restore if something goes badly wrong.
2. **A database dump** right before the import, for a quick rollback of the
   database only:

   ```sh
   pg_dump -h <host> -p <port> -U ecosims -Fc ecodms > before-import.dump
   ```

   In the Docker image, PostgreSQL listens on port 17002 inside the container
   only; other installations may differ.

   On its own, a database dump does not contain the archived files (they live
   under the ecoDMS data folder). Restoring only the database after documents
   have been archived leaves the files and the database out of step.

**Test the restore:** load the ecoDMS backup into a separate test server (this
repo's container setup works: copy the backup to the `restore` folder as
`restore.zip`, as the image's documentation describes). The test server is
then also the staging copy for step 4.

## 4. Procedure

1. **Prepare on a copy.** Restore the production backup into a test server. Run
   the generator there, and check every template with real sample documents
   through the scan folder: each document must match exactly one template, and
   every field must hold the right value.
2. **Switch auto-archive off at first.** Insert the templates with
   "automatically move to archive" off. Matching documents then wait in the
   inbox with the fields filled in, and a person checks them. Switch
   auto-archive on per template once it has proven itself.
3. **Agree on a maintenance window.** No users connected: close all
   ConnectionsManagers and other connections, as the vendor asks before a
   backup.
4. **Back up** (section 3), then stop the scan input. For example, pause the
   scanner, or move new files aside, so nothing is archived during the change.
5. **Apply in one transaction:** attributes, rewriting the existing templates,
   new templates. One `BEGIN … COMMIT`, so a failure leaves nothing half done.
6. **Restart the ecoDMS server**, because it may cache attributes or templates.
7. **Check:**
   - Open the client. Do the attributes appear in Settings?
   - Do the templates open in the Vorlagen Designer, including the ones that
     existed before?
   - Scan one test document per template.
8. **Restart the scan input.** Watch the first days of documents, especially
   for documents matched by more than one template.

**Rollback:** if step 7 fails, and no documents have been archived since the
backup, restore the database dump from step 4. If documents were archived in
the meantime, restore the ecoDMS backup, or remove the templates and attributes
by hand on a copy first.

## 5. What the tooling still needs

The scripts in `tools/` were built for the test server. For production they
need:

- **Configuration instead of fixed values:** the target database connection,
  plus folder, document type and role names that are resolved to IDs in the
  target database.
- **A dry run:** print the SQL and decoded templates without writing anything.
- **One transaction for everything,** including the rewrite of existing
  templates.
- **A check before writing:** ecoDMS version (`patchlevel`), name clashes,
  existing attributes, and that every existing template decodes cleanly.
  Refuse to run if anything is unexpected.
- **A check after writing:** decode every template again, and compare the
  attribute list with the table columns.
- **A log of what was changed,** to make a manual rollback possible.
- **Database access without `podman exec`:** a direct PostgreSQL connection,
  because production won't run in this repo's container.

## 6. Recommendation

Do it once, deliberately: on a restored copy first, then in a maintenance
window with tested backups, with auto-archive off until each template has
proven itself. Keep a record of what was written. Before every ecoDMS update,
check whether the vendor changed the template format, because templates made
this way are only as safe as our understanding of it.
