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
