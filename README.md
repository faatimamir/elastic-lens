# Elastic Lens

A small Flask application for exploring and managing Elasticsearch data. It automatically discovers indices and mapped fields, initially loads 10 documents per selected index, supports all-field or field-specific search, pagination, and JSON document create/update/delete operations.

## Run locally

```powershell
cd "D:\Office\AI ATTORNEY\AI_Attorney\elasticsearch_visualizer"
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
flask --app app run --debug
```

Open http://127.0.0.1:5000. By default the application connects to Elasticsearch at `http://localhost:9200`. Edit `.env` for another URL or authentication method. The app accepts both `ELASTICSEARCH_URL`/`ELASTICSEARCH_USERNAME` and the main project's `ELASTICSEARCH_NODE`/`ELASTICSEARCH_USER` names.

## Safety

Editing replaces the selected document's `_source`; deleting permanently removes it. Elasticsearch system indices (names beginning with `.`) are intentionally hidden from the UI.
