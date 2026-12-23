# Elastic Lens

[![PyPI version](https://img.shields.io/pypi/v/elastic-lens)](https://pypi.org/project/elastic-lens/) [![Python versions](https://img.shields.io/pypi/pyversions/elastic-lens)](https://pypi.org/project/elastic-lens/)

**Python package:** [elastic-lens on PyPI](https://pypi.org/project/elastic-lens/) · **Downloads:** [GitHub Releases](https://github.com/faatimamir/elastic-lens/releases)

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
- Inspect the API through Swagger UI and ReDoc.

## Stack

- **API:** FastAPI, Pydantic, Uvicorn
- **Search:** Elasticsearch Python client
- **UI:** HTML, CSS, vanilla JavaScript
- **Configuration:** python-dotenv

## Install as a Python package

Elastic Lens is published on [PyPI](https://pypi.org/project/elastic-lens/). Install it with pip; the latest version and available distribution files are listed on the [PyPI project page](https://pypi.org/project/elastic-lens/). Pre-built wheel and source distribution files are also available from [GitHub Releases](https://github.com/faatimamir/elastic-lens/releases).

Install the core library:

```bash
pip install elastic-lens
```

The Python API exposes cluster health, index management, document operations, and aggregations:

```python
from elastic_lens import ElasticLens

with ElasticLens("http://localhost:9200") as es:
    print(es.health())
    print(es.indices.list())

    result = es.documents.search(
        "products",
        {"match": {"name": "keyboard"}},
        size=10,
    )
    print(result["hits"]["hits"])

    summary = es.aggregations.run(
        "products",
        {"categories": {"terms": {"field": "category.keyword"}}},
    )
    print(summary["aggregations"])
```

Connection settings can also be supplied through environment variables: `ELASTICSEARCH_URL`, `ELASTICSEARCH_API_KEY`, `ELASTICSEARCH_USERNAME`, and `ELASTICSEARCH_PASSWORD`.

Install the optional web dashboard dependencies and start the UI:

```bash
pip install "elastic-lens[dashboard]"
elastic-lens serve
```

The dashboard opens at [http://127.0.0.1:8000](http://127.0.0.1:8000). The command accepts `--host`, `--port`, and `--reload`. Running `elastic-lens` without a subcommand starts the dashboard with its default local settings.

The package can be installed from a local checkout in editable mode with `pip install -e ".[dashboard,dev]"`.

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

The browser sends the selected profile ID with API requests; each request resolves its own Elasticsearch client. 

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

## Tests

Install the development dependencies and run the helper tests:

```bash
pip install -r requirements-dev.txt
pytest
```

## Safety notes

- Editing replaces the selected document's complete `_source`; it is not a partial update.
- Deleting a document is permanent.
- System indices (names beginning with `.` or `_`) are not accessible through the API.
- This tool has no built-in user authentication or role-based access control. Saved connection profiles are shared by anyone who can reach the application. Keep it bound to localhost or place it behind an authenticated, trusted network boundary; do not expose the application directly to the public internet.
- Keep `ELASTIC_LENS_ENCRYPTION_KEY` private, back it up, and do not commit `.env` or the SQLite database.
