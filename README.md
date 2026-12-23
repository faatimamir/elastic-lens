# Elastic Lens

**Elastic Lens** is a browser-based Elasticsearch data explorer. It opens with a cluster dashboard showing index count, document count, storage usage, and cluster health. Select any visible index from the sidebar or dashboard to inspect its documents, search fields, apply mapping-aware filters, sort results, and manage JSON documents.

The existing interface is kept intact; the Flask server has been replaced with FastAPI. API requests are validated with Pydantic, and interactive API documentation is available through Swagger UI.

## Features

- Open with a cluster dashboard showing health, node count, active shards, index count, document count, and storage usage.
- Search and open indices from the sidebar or dashboard table.
- Automatically discover Elasticsearch indices and mapped fields.
- Hide Elasticsearch system indices from the index list and reject direct access to hidden/system indices.
- Search all fields or a selected mapped field.
- Build multiple filters dynamically from each index mapping, with type-aware operators for text, keyword, numeric, date, and boolean fields.
- Combine filters using AND or OR; remove individual filters or clear all filters.
- Handle nested fields with Elasticsearch nested queries where mapping metadata identifies them.
- Sort results by supported fields and paginate through documents.
- Filter compatible legal indexes by Act title and section number.
- View, create, replace, and delete documents as JSON.
- Select and bulk-delete documents; export selected documents as JSON or CSV.
- Build terms, date histogram, numeric stats, and cardinality aggregations from mapped fields.
- Save multiple Elasticsearch connections with server-side encrypted credentials.
- Collect historical cluster metrics and configure threshold alerts per connection.
- Inspect the API through Swagger UI and ReDoc.

## Stack

- **API:** FastAPI, Pydantic, Uvicorn
- **Search:** Elasticsearch Python client
- **UI:** HTML, CSS, vanilla JavaScript
- **Configuration:** python-dotenv

## Requirements

- Python 3.10+
- Elasticsearch 8.x/9.x compatible server (the project currently pins the Python client to 9.1.0)

## Run locally

### 1. Clone and enter the project

```bash
git clone https://github.com/faatimamir/elastic-lens.git
cd elastic-lens
```

### 2. Create a virtual environment

**Windows PowerShell**

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
```

**macOS / Linux**

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 3. Install dependencies and configure Elasticsearch

```bash
pip install -r requirements.txt
```

Copy the example environment file and edit the Elasticsearch connection details:

**Windows PowerShell**

```powershell
Copy-Item .env.example .env
```

**macOS / Linux**

```bash
cp .env.example .env
```

By default, Elastic Lens connects to `http://localhost:9200`. Configure either an API key or username/password if Elasticsearch security is enabled.

### 4. Start the FastAPI application

```bash
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Open the UI at [http://127.0.0.1:8000](http://127.0.0.1:8000).


## Multiple cluster connections

Each Elastic Lens installation can save multiple Elasticsearch connection profiles. Select the active cluster from the sidebar. The default `.env` connection remains available for existing installations.

Authenticated profiles are encrypted in the local SQLite database. Before saving API-key or username/password profiles, generate and set a persistent encryption key:

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Copy the generated value into `ELASTIC_LENS_ENCRYPTION_KEY` in your private `.env` file. Back up this key securely with the SQLite database. If the key is lost or changed, saved credentials cannot be decrypted. Connection secrets are never returned by the profile API or stored in browser local storage.

The browser sends the selected profile ID with API requests; each request resolves its own Elasticsearch client. The periodic monitoring worker collects metrics for the default connection and every saved profile.

## Document operations

Select documents in the explorer to bulk-delete them or export the selected documents as JSON or CSV. Bulk actions are limited to 500 document IDs per request. Deletion is permanent and requires confirmation in the UI.

## Aggregations

The index explorer includes a mapping-aware aggregation builder for terms distributions, date histograms, numeric statistics, and cardinality estimates. Aggregations accept mapped fields and optional text search; arbitrary Elasticsearch DSL and scripts are not accepted. Nested-field aggregations are not supported yet.

## API documentation

FastAPI exposes interactive documentation automatically:

- Swagger UI: [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)
- ReDoc: [http://127.0.0.1:8000/redoc](http://127.0.0.1:8000/redoc)
- OpenAPI schema: [http://127.0.0.1:8000/openapi.json](http://127.0.0.1:8000/openapi.json)

## Main API routes

| Method | Endpoint                                         | Purpose                          |
| :----- | :----------------------------------------------- | :------------------------------- |
| GET    | `/api/health`                                  | Check Elasticsearch connectivity |
| GET    | `/api/indices`                                 | List available indices           |
| GET    | `/api/indices/{index}/fields`                  | Get flattened field mappings     |
| GET    | `/api/indices/{index}/field-values`            | Suggest values for a field       |
| GET    | `/api/indices/{index}/documents`               | Search and paginate documents    |
| POST   | `/api/indices/{index}/documents`               | Create a document                |
| PUT    | `/api/indices/{index}/documents/{document_id}` | Replace a document's `_source` |
| DELETE | `/api/indices/{index}/documents/{document_id}` | Delete a document                |
| POST   | `/api/indices/{index}/bulk-documents/delete`   | Bulk-delete selected documents   |
| POST   | `/api/indices/{index}/export-documents`        | Export selected JSON or CSV      |
| POST   | `/api/indices/{index}/aggregations`            | Run mapping-aware aggregations   |
| GET/POST | `/api/connections`                           | List or save cluster profiles    |
| POST   | `/api/connections/{id}/test`                  | Test a saved cluster profile     |
| DELETE | `/api/connections/{id}`                       | Remove a saved profile           |
| GET    | `/api/monitoring/history`                     | Read cluster metric history      |
| GET/POST | `/api/monitoring/alerts`                     | List or create alert rules       |
| GET    | `/api/monitoring/events`                      | Read alert events                |

## Tests

Install the development dependencies and run the helper tests:

```bash
pip install -r requirements-dev.txt
pytest
```


## Historical monitoring and alerts

Elastic Lens can retain cluster metric snapshots locally in SQLite. The API exposes history, alert rules, and alert events:

- `GET /api/monitoring/history` — retrieve recent metric snapshots.
- `POST /api/monitoring/collect` — collect and save a snapshot immediately.
- `GET /api/monitoring/alerts` and `POST /api/monitoring/alerts` — list or create threshold rules.
- `DELETE /api/monitoring/alerts/{rule_id}` — remove a rule.
- `GET /api/monitoring/events` — inspect alert events.

Start the periodic collector in a separate terminal, using the same environment and data directory as the API:

```bash
python -m app.monitoring_worker
```

The collector records metrics every 60 seconds by default. Configure it with:

- `ELASTIC_LENS_MONITOR_INTERVAL_SECONDS` — collection interval (minimum 15 seconds; default 60).
- `ELASTIC_LENS_MONITOR_RETENTION_DAYS` — snapshot retention (default 30 days).
- `ELASTIC_LENS_DATA_DIR` — directory for the local SQLite database (default `./data`).

Only run one collector process for each installation. The collector stores data locally; it does not send metrics to an external service. Alerts currently create in-app event records; email and webhook delivery are not included. Indexing/search totals and average query latency are sampled from Elasticsearch's cumulative counters, not calculated as per-interval rates. Available alert metrics include unassigned shards, storage used percentage, JVM heap used percentage, document and index counts, active shards, indexing and search operation counters, and average query latency. An alert event is recorded when a rule changes from healthy to firing, and another event is recorded if it fires again after recovery.

## Safety notes

- Editing replaces the selected document's complete `_source`; it is not a partial update.
- Deleting a document is permanent.
- System indices (names beginning with `.` or `_`) are not accessible through the API.
- This tool has no built-in user authentication or role-based access control. Saved connection profiles are shared by anyone who can reach the application. Keep it bound to localhost or place it behind an authenticated, trusted network boundary; do not expose the application directly to the public internet.
- Keep `ELASTIC_LENS_ENCRYPTION_KEY` private, back it up, and do not commit `.env` or the SQLite database.
