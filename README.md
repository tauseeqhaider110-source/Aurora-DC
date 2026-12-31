# Aurora DC — Open Source Edition

A local-first construction document control register with Python, SQLite,
structured n8n intake, Excel exports and an interactive dashboard.

**Version 1.0.0 · MIT · Fictional test data only**

## Quick start
Requires Python 3.11+.

```sh
python -m venv .venv
# macOS/Linux:
source .venv/bin/activate
# Windows PowerShell (instead):
# .venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m aurora --demo --db data/demo.sqlite3
```

Open http://127.0.0.1:8765. Demo initialization is intended for an empty
database; rerun without `--demo` to retain data. For an empty working
register, use `python -m aurora --db data/aurora.sqlite3`.

## Workflow

1. Register an incoming transmittal and one or more submittals/documents.
2. Review the latest revision; record the decision and note.
3. For a resubmission, create a new transmittal with the same document
   reference and a higher integer revision. Earlier revisions remain in history.
4. Search or filter the MDR and export Excel (KPI, MDR, revision history,
   transmittals, review history).
5. Overdue = latest revision pending review with due date before today's local
   date. Approved includes Approved with Comments; returned/rejected is a
   separate KPI. Superseded revisions do not contribute to active KPIs.

## Integration
Import `n8n/intake.json` into a locally running n8n instance on the same host,
not a container or cloud instance. In **Register Transmittal**, replace
`REPLACE_WITH_LOCAL_SESSION_TOKEN` with the temporary token printed by
Aurora at startup. Change the reference before repeating an intake.
Run the manual trigger. The workflow sends structured JSON, not PDFs;
do not share a workflow containing the live token. The server does not
accept remote connections. The n8n workflow is an integration example,
not a preconfigured email or OCR pipeline.

Endpoints:
- GET /api/register — JSON snapshot including KPIs, revisions and events.
- GET /api/export — XLSX export.
- POST /api/transmittals — JSON format shown in examples/transmittal.json.
- POST /api/review — JSON with revision_id (integer), status and note.

POST requests require application/json and X-Aurora-Token. The example
transmittal dates are fictional fixed dates; the seeded demo uses relative dates.
The dashboard also supports manual multi-document submissions and JSON import.

## Tests
```sh
python -m unittest discover -s tests -v
```

## Scope and limitations
This independently written edition does not include any private Aurora
implementation or employer documents. It tracks document metadata, not
original PDF binaries, stamps, official distribution or email attachments.
It is single-user, local-only, and does not provide identity management,
role-based approval, certified audit immutability, OCR, retention policies
or project tenancy. The SQLite database can be edited by its filesystem owner.
Use it as a learning or prototyping tool; production use requires further
security and information-governance engineering.

See [CONTRIBUTING.md](CONTRIBUTING.md), [SECURITY.md](SECURITY.md) and
[LICENSE](LICENSE).
