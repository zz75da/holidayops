# API changelog

The committed contract is [openapi.json](openapi.json); CI regenerates it from the code and
fails when it differs (`holidayops-api openapi`). On a pull request it also compares the
document with the base branch: a change that can break a client (operation, parameter,
property or success response removed; parameter or property newly required) needs a new
`info.version` and a section below whose heading starts with that version and says
**Breaking**. URL versioning (`/v1`, ADR 024) changes only for a major break.

## 0.1.0

First committed contract: `/v1` requests, dossiers, tasks, stats, purchasing and system
endpoints, with documented error responses (400, 401, 403, 404, 409, 413, 422).
