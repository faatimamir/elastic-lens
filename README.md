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
- This tool has no user authentication or role-based access control. Keep it bound to localhost or place it behind an authenticated, trusted network boundary. Do not expose the document-management endpoints directly to the public internet.
