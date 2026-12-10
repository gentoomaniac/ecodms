# ecoDMS template lab

A local test setup for [ecoDMS](https://www.ecodms.de), a document management
system, built to work out how its **classification templates**
("Klassifizierungsvorlagen") and **custom attributes** are stored. The goal is a
one-off import: analyse sample documents, generate templates from them and
write them straight into the ecoDMS database, because the ecoDMS API can't
create templates.

What we have learned so far is in
[docs/ecodms-db-findings.md](docs/ecodms-db-findings.md).

## Requirements

- Linux with rootless [podman](https://podman.io)
- A desktop session with an X server (XWayland is fine on Wayland) for the
  desktop client
- About 4.5 GB of disk space for the two images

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

## Layout

| Path | Content |
|---|---|
| `bin/` | Scripts that run the server and the client |
| `podman/client/` | Client image: Containerfile and tray window config |
| `tools/` | Python scripts that create custom attributes and templates in the database, and the template codec with its tests |
| `docs/` | Findings about the ecoDMS database, the template format and custom attributes |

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

1. Server starten: `bin/ecodms-server up`.
2. Client starten: `bin/ecodms-client`. Im kleinen Fenster „stalonetray“ per
   Rechtsklick auf das ecoDMS-Symbol mit `127.0.0.1`, Port `17001` verbinden,
   als `ecodms` anmelden (nicht als `ecoSIMSAdmin`), dann `bin/ecodms-client`
   noch einmal aufrufen.
3. Ordner und Dokumentenarten in den Einstellungen des Clients anlegen; ihre
   IDs stehen in `classify01.systemordner` und `classify01.documentenart`.
4. Attribute anlegen: `tools/create_attribute.py NAME [String|Numeric]`.
5. Vorlagen schreiben: `tools/create_template.py` ist ein Beispiel. Es legt die
   feste Vorlage „Fortum Test“ an (braucht das Attribut `Kundnummer`; Ordner 1
   und Dokumentenart 2 sind fest eingetragen). Ein eigener Generator baut auf
   `tools/ecodms_template.py` auf und setzt seine eigenen Werte.
6. Testen: eine passende PDF nach `~/.cache/ecodms-work/server/scaninput/`
   kopieren. Nach etwa 30 Sekunden steht das Ergebnis in
   `classify01.klassifizierung` (Spalte `changeid` = `ScanInput`).

Vorher immer eine Sicherung der Datenbank machen:

```sh
podman exec -e PGPASSWORD=eco ecodms-server sh -c \
  'PG=$(ls -d /usr/lib/postgresql/*/bin | tail -1); $PG/pg_dump -h 127.0.0.1 -p 17002 -U ecosims -Fc ecodms' \
  > ~/.cache/ecodms-work/backup.dump
```

Die archivierten Dateien unter `/srv/data` sind nicht Teil dieser Sicherung
(siehe `docs/ecodms-db-findings.md`, Abschnitt 5).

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
