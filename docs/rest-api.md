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

The helper `tools/create_folder.py` shows how a call is made from the host.
