# Plan: adding templates to a production ecoDMS

How the scripted process from this repo could be used to add custom attributes
and classification templates to a production ecoDMS database, what can go
wrong, and how to make it safe.

**In short:** it's doable, but it's more than adding rows. It changes the
database structure and possibly existing templates, the vendor doesn't support
it, and it needs a tested full backup, a rehearsal on a copy and a maintenance
window.

**Status:** a plan. Everything so far has only been tested on the throwaway test
server in this repo (build 26.01-04, PostgreSQL 16). Nothing here has been run
against a production system.

## 1. It is less harmless than it looks

| What the import does | Why it matters |
|---|---|
| **Changes the database structure.** Each new custom attribute adds a column (`ALTER TABLE classify01.klassifizierungstemplate ADD COLUMN …`). Through table inheritance it also appears on `klassifizierung` (all documents) and `vorklassifizierung`. | The `ALTER` needs an exclusive lock on all three tables. While it waits for that lock, every other query on these tables queues behind it, reads included, so the whole DMS can freeze. Inside one transaction, the lock is held until `COMMIT`. On PostgreSQL 11 or newer, adding a column with a constant default doesn't rewrite the table. On older versions, a String attribute (`DEFAULT ''`) rewrites the whole `klassifizierung` table while holding the lock. |
| **May change existing templates.** Every template has one slot per custom attribute (see [template-format.md](template-format.md)). On the test server the server read a template with fewer slots than attributes without trouble (a GUI-made one, 9 slots, ran against 15 attributes). What the **client** does with such a template, or with a template that `reencode_templates.py` padded, is **untested**. `reencode_templates.py` rewrites every stored template, including the ones users made and rely on. | The rewrite is only needed if the client can't cope with old-shape templates, which is unknown. If it isn't needed, don't run it. If you do, run it with `--dry-run` first, and see "Open question" below. |
| **Archives documents automatically.** Templates with "automatically move to archive" archive matching scans without anyone looking at them. | A wrong keyword or field box files documents in the wrong folder, with wrong values, or files one document several times when it matches several templates. Archived documents get revisions and history entries. Cleaning up is manual work, and retention rules may forbid deleting documents. |
| **Bypasses the application.** The server and the clients may cache attributes and templates. ecoDMS may keep other bookkeeping we haven't seen. | On the test server a new attribute and new templates were used by the next scan without a restart; whether the clients need a reload is untested. Something may only break later, for example at the next ecoDMS update. |
| **Depends on an undocumented format and is unsupported.** The template data and table layout were worked out by comparing database dumps. | A future ecoDMS version can change them without notice. The vendor may refuse support for the installation as a whole, not just for this change. And the change can't be told apart from client-made data afterwards. |

**Open question, to settle on the restored copy first:** create an attribute in
the client's Settings and compare `classify01.userdata` before and after. If the
client rewrites the existing templates itself, or the server reads old-shape
templates without trouble, then **create the attributes by hand in the client**
(the vendor's supported path) and only insert the new templates by script. That
removes both the schema change by our own code and the rewrite of user-made
templates.

**New findings that change the risks:**
- Script-made templates have no sample image and the Template Designer shows
  another template's page for them; the designer may also not know attributes
  made by script until the client is restarted, and saving there could drop
  them (guess). Test this on the copy with a client before telling users.
- The vendor's REST API v2 can create folders and re-classify archived
  documents (`docs/rest-api.md`, `docs/folders.md`), but it is off by default
  and switching it on means changing a server property and restarting. It is
  not a reason to switch it on in production: folders can be created in the
  client, or by SQL (`tools/create_folder.py --sql`).
- Removing documents by API only moves them to the trash; no call to delete
  for good was found.

**Ask the vendor first** whether they offer a template import or a paid service
for this, and get written approval if you go ahead.

## 2. Check the target installation

The test server's values can't be copied to production. Before writing anything,
check:

- **IDs:** folders (`classify01.systemordner.oid`), document types
  (`classify01.documentenart.daid`) and roles (e.g. `r_ecodms`) have different
  IDs and names. The generator must look them up by name and stop if one is
  missing.
- **Existing attributes:** they and their order (`public.dynattribute.id`)
  decide the slot layout of every template. The IDs have gaps (on the test
  server: 3, then 37), so never assume consecutive IDs.
- **Names:** template names (`classify01.userdata`) and attribute names must not
  clash with existing ones.
- **ecoDMS version:** it must match the one the format was worked out on. Check
  the `patchlevel` row in `classify01.userdata`; it was `26013` on the test
  server. On a different version, repeat the format checks first.
- **PostgreSQL version:** check `SELECT version();`. Below 11, see the lock row
  in section 1.
- **Number of archives:** everything was worked out on a single archive
  (`classify01`, `public.ecosimsarchive_001`). Check
  `SELECT nspname FROM pg_namespace WHERE nspname LIKE 'classify%';`. If there
  is more than one, stop.
- **Text recognition:** production scans may be images that are OCR'd, not PDFs
  with a text layer. Keywords and box positions must work on the OCR text.

## 3. Backups (mandatory)

Before any change, take both of these, and check that they can be restored:

1. **A full backup.** Use ecoDMS's own backup (OneClick Backup in the client, or
   `ecoDMSBackupConsole`), which contains the database *and* the archived files.
   With the Docker image, an alternative is a copy or snapshot of the whole data
   volume (`/srv/data`, which holds both PostgreSQL and the files) while the
   container is stopped. This is the backup to restore if something goes badly
   wrong.
2. **A database dump** right before the import, for a quick rollback of the
   database only:

   ```sh
   pg_dump -h <host> -p <port> -U ecosims -Fc ecodms > before-import.dump
   ```

   - **Port:** in the Docker image, PostgreSQL listens on port 17002 inside the
     container only.
   - **Restore with a matching tool:** use a `pg_restore` at least as new as
     the `pg_dump` that wrote the dump. The Docker image contains several
     PostgreSQL versions, and `ls -d /usr/lib/postgresql/*/bin | tail -1` picks
     the newest (19), while the server runs 16.
   - **Files aren't in it:** a database dump doesn't contain the archived files.
     Restoring only the database after documents were archived leaves the files
     and the database out of step.

**Test the restore and make a copy for the rehearsal:**

- **Same version:** run a test server with exactly the production ecoDMS
  version. Change the image tag in `bin/ecodms-server`.
- **How to restore:** a restore only works into an empty data folder, so use a
  new container. Copy the backup to `restore/restore.zip` before its first start,
  as the image's documentation describes. This hasn't been verified here.
- **Personal data:** the copy holds real documents and personal data. Keep it on
  a protected machine and delete it afterwards.
- **Licence:** check with the vendor, or your licence terms, whether running a
  restored copy is allowed.

## 4. Procedure

1. **Rehearse on the copy.** Run the generator there. Check every template with
   real sample documents through the scan folder: each document must match
   exactly one template, and every field must hold the right value. Settle the
   open question from section 1 here.
2. **Insert templates with auto-archive off at first.** Matching documents then
   wait in the inbox with the fields filled in, and a person checks them. Switch
   auto-archive on per template once it has proven itself.
3. **Agree on a maintenance window**, with no users working.
4. **Stop all input, then back up.**
   - Stop or pause every way documents get in:
     - the scan input folder and the file import folder (`fileimport`)
     - mail import, the REST API and anything that uses it
     - the web client, Office/Outlook plugins and the ecoDMS printer
     - ecoWORKZ workflows
   - Check that no ConnectionsManager is connected and inbox processing is idle.
   - Only then take both backups from section 3.
   - Nothing may change in ecoDMS between the backup and step 8.
5. **Apply:** attributes (unless created in the client), rewritten existing
   templates (if needed), new templates.
   - The test tools do this in **three separate steps and database
     sessions**: `create_attribute.py` (one transaction per attribute), then
     `reencode_templates.py --dry-run` and without `--dry-run` (all templates
     in one transaction), then `create_template.py` (all templates in one
     transaction). Between the first and the second step the stored templates
     are in the old shape. The test server tolerated that, and
     `reencode_templates.py` can simply be run again after a failure, but a
     failed run leaves the attributes created. That is why the maintenance
     window with stopped input matters.
   - A production tool should do all three in one transaction (see section 5),
     started with `SET lock_timeout = '5s';`. If it times out, something still
     has a transaction open (a user, or a server background job such as OCR or
     indexing): find it and retry. A failure then rolls everything back.
6. **Restart the ecoDMS server, and all clients and ConnectionsManagers.** On
   the test server the server needed no restart, but the clients were not
   checked, and a restart costs little.
7. **Check:**
   - Do the attributes appear in Settings?
   - Do all templates open in the Vorlagen Designer, including the ones that
     existed before?
   - Scan one real but non-sensitive sample per template. With auto-archive
     off, it stays in the inbox. Check the fields, then delete it from the inbox;
     never archive it.
8. **Restart all input.** Watch the first days of documents, especially for
   documents matched by more than one template.

**Rollback:**

- **Step 5 failed:** the transaction rolled back by itself; nothing has changed.
- **Step 7 failed, nothing archived since the backup:**
  1. Stop the ecoDMS server.
  2. Restore the dump:
     `pg_restore -h <host> -p <port> -U ecosims --clean --if-exists -d ecodms before-import.dump`
     (or drop and recreate the database and restore into it).
  3. Start the server again.
- **Documents were archived since the backup:**
  - Restoring the full backup resets database and files to the backup point.
  - Every document added since then is lost and must be found and imported
    again.
  - The alternative is to remove the templates and attributes by hand, after
    trying that on a copy.

## 5. What the tooling still needs

The scripts in `tools/` were built for the test server. For production they
need:

- **Configuration instead of fixed values:** the target database connection,
  plus folder, document type and role names that are resolved to IDs in the
  target database.
- **A dry run:** print the SQL and decoded templates without writing anything.
- **One transaction for everything** (attributes, padding, new templates) with `lock_timeout` set. The test tools use three separate sessions, see step 5 in section 4.
- **A check before writing:**
  - ecoDMS version (`patchlevel`), PostgreSQL version, number of archives, name
    clashes and the existing attributes.
  - Every existing template must decode **and re-encode to exactly the stored
    bytes**.
  - Refuse to run if a template uses a feature the decoder has never seen: these
    are likely in user-made templates, for example `REGEX:` or `BAR:` keywords,
    header/footer recognition, multi-page or page-shift fields, Numeric fields,
    or several rights.
- **A check after writing:** decode every template again, and compare the
  attribute list with the table columns.
- **Unique attribute column names:** `dyn_0_<ms>` names can collide when several
  attributes are created in the same millisecond. The generator has to make
  them unique itself.
- **A record of the change:** keep all of these for as long as the archived
  documents:
  - the generator version (git commit), its input and configuration
  - the generated SQL
  - the decoded templates before and after
  - the dumps from before and after
  - the test results

  Templates decide how documents are filed, so the change belongs in the
  process documentation (Verfahrensdokumentation) or change log: who, when, why,
  and the test evidence. ecoDMS won't log it.
- **Database access without `podman exec`:** a direct PostgreSQL connection,
  because production won't run in this repo's container.

## 6. Recommendation

Do it once, deliberately:
- on a restored copy first, which also settles the open question
- then in a maintenance window, with tested backups
- with auto-archive off until each template has proven itself

If the client can create the attributes, do that by hand and let the script
only insert templates.

Before every ecoDMS update, check whether the vendor changed the template
format. Templates made this way are only as safe as our understanding of it.
