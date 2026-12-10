# ecoDMS template lab

A local test setup for [ecoDMS](https://www.ecodms.de), a document management
system, built to work out how its **classification templates**
("Klassifizierungsvorlagen") and **custom attributes** are stored. The goal is a
one-off import: analyse sample documents, generate templates from them and
write them straight into the ecoDMS database, because the ecoDMS API can't
create templates.

What we have learned so far is in
[docs/ecodms-db-findings.md](docs/ecodms-db-findings.md). How this could be used
on a production system, and its risks, is in
[docs/production-plan.md](docs/production-plan.md).

## Requirements

| Tool | Needed for |
|---|---|
| Linux with rootless [podman](https://podman.io) | Server and client containers, and the database scripts in `tools/` (they run `podman exec`) |
| A desktop session with an X server (XWayland is fine on Wayland) | The desktop client window (`DISPLAY` must be set) |
| Python 3.10 or newer (tested with 3.14), standard library only | `tools/` |
| `pdftotext` from poppler (`poppler-utils` on Debian/Ubuntu, `app-text/poppler` on Gentoo) | Reading text and positions from sample PDFs (`pdftotext -layout`, `pdftotext -bbox`) to choose keywords and field boxes |
| About 4.5 GB of disk space | The two images (server 2.75 GB, client 1.5 GB) |

PostgreSQL tools on the host are not needed: `psql` and `pg_dump` run inside the
server container. With Docker instead of podman, see
[Using Docker instead of podman](#using-docker-instead-of-podman).

## Server

`bin/ecodms-server` runs the official image `docker.io/ecodms/ecodms:26.01-04`
as the container `ecodms-server`:

```sh
bin/ecodms-server up       # start
bin/ecodms-server logs     # follow the log
bin/ecodms-server status
bin/ecodms-server down     # stop and remove the container, keep the data
bin/ecodms-server reset    # remove the container and all data
```

The data is kept in `~/.cache/ecodms-work/server/` (set `ECODMS_DATA` to use
another folder). The ports are bound to localhost only:

| Port | Use |
|---|---|
| 17001 | Desktop client connections |
| 17004 | REST API |
| 17005 | Web client (off until switched on in the client's Settings) |

PDFs copied into `~/.cache/ecodms-work/server/scaninput/` are picked up by the
server within about 30 seconds. If they match a template with automatic
archiving, they are archived right away; otherwise they wait in the inbox.

## Desktop client

`bin/ecodms-client` runs the ecoDMS desktop client in a container built from
`podman/client/Containerfile`. The client comes from the vendor's apt
repository. Its settings are kept in `~/.cache/ecodms-work/client-home/`.

1. Run `bin/ecodms-client`. The first run builds the image, then opens a small
   window titled **stalonetray**, which holds the ecoDMS ConnectionsManager's
   tray icon.
2. Right-click the icon and connect to server `127.0.0.1`, port `17001`.
3. Run `bin/ecodms-client` again to open the client.

Quitting the ConnectionsManager stops the container, client included.
`bin/ecodms-client build` rebuilds the image.

### Logins

A fresh server asks for a new password at the first login.

| User | Default password | Use |
|---|---|---|
| `ecodms` | `ecodms` | Working with documents and templates (has the inbox and template rights) |
| `ecoSIMSAdmin` | `ecoSIMSAdmin` | Settings only: no inbox, can't classify or edit templates |

The server runs as a 30-day trial. The trial popup at start-up only advertises;
close it with **CLOSE**.

## Database access

PostgreSQL runs inside the server container:

```sh
podman exec -it -e PGPASSWORD=eco ecodms-server sh -c \
  'PG=$(ls -d /usr/lib/postgresql/*/bin | tail -1); $PG/psql -h 127.0.0.1 -p 17002 -U ecosims ecodms'
```

## Script-made templates in the client

The Template Designer shows the wrong sample page for script-made templates
and may not list script-made attributes until the client and the
ConnectionsManager are restarted (guess). Don't save such a template with OK in
the designer. Details: [docs/template-format.md](docs/template-format.md).

## Folders

`tools/create_folder.py PARENT NAME` creates a subfolder (for example
`Electricity` / `Fortum`) unless it exists, through the vendor's REST API, or
with `--sql` by writing the same rows. Template specs name the folder they file
into. See [docs/folders.md](docs/folders.md) and
[docs/rest-api.md](docs/rest-api.md).

## Testing templates against the server

`tools/test_templates.py CASES.json...` drops each document of a case file
into the scan input folder, waits until the server has archived it, and
compares the classification rows with the values you expect: a list of
`{"pdf": ..., "rows": 1, "expect": {name: value}}`, where a name is a custom
attribute or a built-in column (`bemerkung`, `docart`, `mainfolder`, `folder`,
`Datum`) and a value is a text, `"any"` or `"empty"`. A documented example with
made-up values is `tools/examples/cases.json` (it needs your own PDF named
`example-invoice.pdf` next to it). The run prints a table per document and
exits with status 1 on any mismatch or timeout. Every case needs
its own file (documents are found again by their checksum), and the documents
stay in the archive afterwards.

**Keep real cases out of the repository:** the invoices and their numbers are
personal data. Put them under `~/.cache/ecodms-work/template-cases/` and give
the path as an argument.

## Using Docker instead of podman

The scripts are written for rootless podman. With Docker, run the same
containers by hand. The commands below assume ordinary (rootful) Docker without
user-namespace remapping; rootless Docker or `userns-remap` behave differently.
This hasn't been tested, because the machine this repo was built on has no
Docker.

**Server:**

```sh
D=~/.cache/ecodms-work/server
mkdir -p $D/data $D/scaninput $D/backup $D/restore $D/fileimport $D/fileimport_move
docker run -d --name ecodms-server \
  -p 127.0.0.1:17001:17001 -p 127.0.0.1:17004:8080 -p 127.0.0.1:17005:8180 \
  -v $D/data:/srv/data -v $D/scaninput:/srv/scaninput \
  -v $D/backup:/srv/backup -v $D/restore:/srv/restore \
  -v $D/fileimport:/srv/fileimport -v $D/fileimport_move:/srv/fileimport_move \
  docker.io/ecodms/ecodms:26.01-04
```

`down`, `logs` and `status` become `docker rm -f ecodms-server`,
`docker logs -f ecodms-server` and
`docker ps -a --filter 'name=^ecodms-server$'`. The server writes its data
as root, so a reset needs `sudo rm -rf ~/.cache/ecodms-work/server`
(podman uses `podman unshare` for this).

**Client:** Docker has no `--userns keep-id`. Without user-namespace
remapping (the default), `--user` alone gives the same result: files in the
client home belong to you.

```sh
docker build -t localhost/ecodms-client:26.01 podman/client
H=~/.cache/ecodms-work/client-home
mkdir -p $H && mkdir -p -m 700 $H/.xdg-runtime
docker run -d --rm --name ecodms-client \
  --network host --user "$(id -u):$(id -g)" \
  -e DISPLAY -e HOME=/home/ecodms -e QT_X11_NO_MITSHM=1 \
  ${XAUTHORITY:+-e XAUTHORITY=/tmp/.Xauthority -v "$XAUTHORITY:/tmp/.Xauthority:ro"} \
  -v /tmp/.X11-unix:/tmp/.X11-unix:ro -v $H:/home/ecodms --shm-size 512m \
  -e XDG_RUNTIME_DIR=/home/ecodms/.xdg-runtime -e LIBGL_ALWAYS_SOFTWARE=1 \
  -e QT_QPA_PLATFORM=xcb -e LD_LIBRARY_PATH=/opt/ecodms/ecodmsclient \
  -w /opt/ecodms/ecodmsclient localhost/ecodms-client:26.01 \
  sh -c 'stalonetray -c /etc/stalonetrayrc & sleep 1; exec ./ecodmssinglesignon'
```

`DISPLAY` must be set. After connecting in the tray window, open the client
with
`docker exec -d -w /opt/ecodms/ecodmsclient ecodms-client ./ecodmsclient`.

**Database scripts in `tools/`:** they call `podman exec`. Put a small
`podman` shim that forwards to Docker first in your `PATH`, e.g. in
`~/bin/podman`:

```sh
#!/bin/sh
exec docker "$@"
```

This is enough for `tools/`. It is not enough for `bin/ecodms-server` and
`bin/ecodms-client`, which use podman-only options (`podman unshare`,
`--userns keep-id`, `podman image exists`), so use the commands above for
those.

## Layout

| Path | Content |
|---|---|
| `bin/` | Scripts that run the server and the client |
| `podman/client/` | Client image: Containerfile and tray window config |
| `tools/` | Python scripts that create custom attributes and templates in the database, test them against the server, and the template codec with its tests |
| `docs/` | Findings about the ecoDMS database, the template format, custom attributes, folders and the REST API |

## Kurzanleitung (Deutsch)

### Wozu das Ganze

ecoDMS erkennt eingehende Dokumente anhand von **Klassifizierungsvorlagen**
und füllt dabei Ordner, Dokumentenart, Datum und eigene Felder
(**benutzerdefinierte Attribute**) automatisch aus. Über die API lassen sich
Vorlagen nicht anlegen. Dieses Repo zeigt, wie man Attribute und Vorlagen
direkt in die ecoDMS-Datenbank schreibt, und hat dafür eine Testumgebung und
Skripte. Bewiesen ist: Eine per Skript geschriebene Vorlage wird vom Server
benutzt, eine neu eingescannte Rechnung wird automatisch archiviert und die
Felder werden aus der Seite gelesen.

### Benutzung in Kürze

Benötigt werden podman (oder Docker, siehe „Using Docker instead of podman“),
eine grafische Sitzung mit X-Server (XWayland genügt), Python 3.10 oder neuer
und `pdftotext` (poppler). Die Tabelle unter „Requirements“ oben nennt die Details.

1. Server starten: `bin/ecodms-server up`.
2. Client starten: `bin/ecodms-client`. Im kleinen Fenster „stalonetray“ per
   Rechtsklick auf das ecoDMS-Symbol mit `127.0.0.1`, Port `17001` verbinden,
   als `ecodms` anmelden (nicht als `ecoSIMSAdmin`), dann `bin/ecodms-client`
   noch einmal aufrufen.
3. Ordner und Dokumentenarten in den Einstellungen des Clients anlegen; ihre
   IDs stehen in `classify01.systemordner` und `classify01.documentenart`.
   Unterordner legt `tools/create_folder.py ELTERNORDNER NAME` an (siehe
   `docs/folders.md`); die Vorlagen nennen den Ordner mit seinem Namen.
4. Attribute anlegen: `tools/create_attribute.py NAME [String|Numeric]`.
   Danach vorhandene Vorlagen an die neue Attributliste anpassen:
   `tools/reencode_templates.py --dry-run` zeigt, was sich ändert, ohne
   `--dry-run` wird geschrieben. Das schreibt auch Vorlagen um, die jemand im
   Client gemacht hat. Zwischen Schritt 4 und diesem Aufruf (zwei getrennte
   Datenbank-Sitzungen) haben die Vorlagen kurz die alte Form; der Testserver
   kam damit zurecht.
5. Vorlagen schreiben: `tools/create_template.py SPEC.json...` baut Vorlagen
   aus JSON-Beschreibungen (Beispiele in `tools/templates/`: Stichwörter,
   Felder mit Position auf der Seite oder fester Text). Die Attribute aus der
   Beschreibung und der Ordner (mit Namen) müssen schon existieren; Dokumentenart 2
   ist fest eingetragen. Mit `--replace` werden gleichnamige Vorlagen überschrieben. Alle
   Beschreibungen werden zuerst geprüft, dann in einem Schritt geschrieben.
6. Testen: eine passende PDF nach `~/.cache/ecodms-work/server/scaninput/`
   kopieren. Nach etwa 30 Sekunden steht das Ergebnis in
   `classify01.klassifizierung` (Spalte `changeid` = `ScanInput`).

7. Vorlagen prüfen: `tools/test_templates.py FAELLE.json...` kopiert jede PDF
   aus der Fallliste in den Scan-Ordner, wartet bis der Server sie archiviert
   hat und vergleicht die Felder mit den erwarteten Werten (ein Beispiel mit
   erfundenen Werten: `tools/examples/cases.json`, dazu braucht man eine eigene
   PDF `example-invoice.pdf` daneben). Bei einer Abweichung oder
   Zeitüberschreitung endet das Programm mit Fehlerstatus. Jede PDF darf nur
   einmal vorkommen, und die Dokumente bleiben danach im Archiv. Echte
   Rechnungen und ihre Werte gehören nicht ins Repository, sondern nach
   `~/.cache/ecodms-work/template-cases/`.

Achtung beim Vorlagen-Designer des Clients: Für Vorlagen aus den Skripten zeigt
er die falsche Beispielseite (die Göta-Rechnung) und kennt die neuen Attribute
vielleicht erst nach einem Neustart von Client und ConnectionsManager (Vermutung).
Solche Vorlagen nicht dort mit OK speichern; Einzelheiten in
`docs/template-format.md`.

Für ein Produktivsystem gibt es einen eigenen Plan mit Risiken und
Sicherungen: [docs/production-plan.md](docs/production-plan.md).

Vorher immer eine Sicherung der Datenbank machen:

```sh
podman exec -e PGPASSWORD=eco ecodms-server sh -c \
  'PG=$(ls -d /usr/lib/postgresql/*/bin | tail -1); $PG/pg_dump -h 127.0.0.1 -p 17002 -U ecosims -Fc ecodms' \
  > ~/.cache/ecodms-work/backup.dump
```

Die archivierten Dateien unter `/srv/data` sind nicht Teil dieser Sicherung
(siehe `docs/ecodms-db-findings.md`, Abschnitte 5 und 6).

### Wichtige Regeln

- **Erst Attribute, dann Vorlagen.** Jede Vorlage hat pro Attribut einen
  Platz, in der Reihenfolge von `dynattribute.id`. Ein neues Attribut ändert
  also die Form aller Vorlagen; bestehende Vorlagen müssen danach neu
  geschrieben werden.
- **Schlagwörter müssen wörtlich im Text stehen**, und zwar in der Textebene
  der PDF, nicht im Logo (mit `pdftotext` prüfen). Sie müssen eindeutig sein,
  sonst passt ein Dokument auf mehrere Vorlagen und bekommt mehrere
  Klassifizierungen.
- **Feldboxen** werden in Pixeln der Seitengrafik gespeichert (etwa 2,97 Pixel
  pro PDF-Punkt). 1–2 Punkte Rand um den Text lassen.
- **Neue Vorlagen** wirken ohne Neustart beim nächsten Scan. Ob neue
  Attribute einen Neustart des Servers brauchen, ist noch nicht geprüft.
  Bereits archivierte Dokumente werden nicht automatisch neu klassifiziert.
- **Nur in die Testumgebung schreiben.** Bei einer echten Installation zuerst
  eine Sicherung machen und mit einer Kopie üben.

### So weist man einen Agenten an

Ein Agent (z. B. Claude Code) kann auf diesen Ergebnissen weiterbauen. Gib ihm
diese Punkte mit:

1. **Erst lesen:** `README.md`, `docs/ecodms-db-findings.md`,
   `docs/template-format.md`, `docs/custom-attributes.md` und den Code in
   `tools/`. Dort steht, was bestätigt ist und was nur vermutet wird.
2. **Auf den Werkzeugen aufbauen**, nicht neu erfinden: Vorlagen immer über
   `tools/ecodms_template.py` kodieren und dekodieren. Dessen Tests
   (`python3 -m unittest` in `tools/`) müssen grün bleiben.
3. **Vor jeder Änderung an der Datenbank sichern** (Befehl siehe oben unter
   „Benutzung in Kürze“).
4. **Jede Vorlage vollständig testen:** passende PDF in den Scaninput-Ordner
   legen und in `classify01.klassifizierung` nachsehen, ob jedes Feld den
   richtigen Wert hat und das Dokument nur auf eine Vorlage passt.
5. **Unbekanntes nicht raten:** Wenn sich ein Teil des Formats nur durch einen
   Vergleich mit dem Client klären lässt, soll der Agent anhalten und genau
   beschreiben, was im Client anzulegen ist (dann vorher und nachher eine
   Sicherung der Datenbank machen und beide vergleichen).
6. **Neue Erkenntnisse festhalten:** in `docs/`, mit „bestätigt“ oder
   „Vermutung“ markiert.

Beispiel-Auftrag:

> Lies README.md und alle Dateien in docs/. Baue mit tools/ecodms_template.py
> eine Vorlage für Rechnungen von Lieferant X: Schlagwörter aus der Textebene,
> Felder für Rechnungsnummer, Datum und Betrag. Sichere vorher die Datenbank,
> teste mit zwei Rechnungen über den Scaninput-Ordner und berichte pro Feld,
> ob der Wert stimmt. Halte neue Erkenntnisse in docs/ fest.

### Arbeit mit Sub-Agenten

So ist dieses Repo entstanden, und so lässt sich die Arbeit effizient
aufteilen:

- **Ein Koordinator, mehrere Worker:** Der Haupt-Agent spricht mit dem
  Menschen, plant und verteilt die Arbeit. Größere Aufgaben gibt er an
  Worker-Agenten (hier: ein günstigeres Modell wie Sonnet). Kleine Aufgaben
  erledigt er selbst.
- **Jeder Worker in seinem eigenen Git-Worktree und Branch.** So stören sich
  parallele Agenten nicht im Arbeitsverzeichnis. Der Worker committet atomar:
  eine Änderung pro Commit, mit Code, Tests und Doku zusammen. Er pusht nie
  und fasst `main` nicht an.
- **Jede Änderung wird geprüft:** Ein eigener Reviewer-Agent liest den Branch
  (nur lesend), prüft die Fakten gegen Code und Datenbank und antwortet mit
  „APPROVED“ oder „CHANGES REQUIRED“ und konkreten Punkten. Erst nach der
  Freigabe führt der Koordinator den Branch in `main` zusammen (per
  Fast-Forward, also ohne zusätzlichen Merge-Commit) und pusht.
- **Lange Aufgaben laufen im Hintergrund**, damit die Unterhaltung mit dem
  Menschen weitergeht. Der Koordinator meldet, welches Modell ein Agent nutzt.
- **Ein guter Auftrag enthält:**
  - das Ziel in einem Satz und wozu es dient
  - welche Dateien zuerst zu lesen sind
  - was schon bekannt ist, und was schon ausgeschlossen wurde
  - die Umgebung: was läuft, was nicht angefasst werden darf, wo
    Zwischenergebnisse hinkommen (`~/.cache/ecodms-work/`, nicht `/tmp`)
  - nummerierte Aufgaben mit einem prüfbaren Ergebnis
  - wann der Agent anhalten und fragen soll, statt zu raten
  - das gewünschte Format des Berichts: Commits, Belege, offene Fragen
- **Geteilten Zustand schützen:** Die Datenbank des Testservers ist für alle
  Agenten dieselbe. Es darf immer nur ein Agent auf einmal in die Datenbank
  schreiben. Reviewer bekommen nur Lesezugriff. Vor größeren Änderungen wird
  gesichert. Ein Beispiel, warum: `create_attribute.py --help` hat einmal ein
  Attribut namens „--help“ angelegt, während ein Worker lief.
- **Agenten sparsam einsetzen:** Nur unabhängige Aufgaben parallel
  starten. Den Bericht des Workers nicht doppelt nachprüfen, dafür ist der
  Reviewer da. Kleine Prüfungen macht der Koordinator selbst.
