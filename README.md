# Elastic Lens

[![PyPI](https://img.shields.io/pypi/v/elastic-lens)](https://pypi.org/project/elastic-lens/)
[![Downloads](https://static.pepy.tech/personalized-badge/elastic-lens?period=total&units=INTERNATIONAL_SYSTEM&left_color=BLACK&right_color=GREEN&left_text=downloads)](https://pepy.tech/projects/elastic-lens)
[![Python](https://img.shields.io/pypi/pyversions/elastic-lens)](https://pypi.org/project/elastic-lens/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Tests](https://github.com/faatimamir/elastic-lens/actions/workflows/tests.yml/badge.svg)](https://github.com/faatimamir/elastic-lens/actions/workflows/tests.yml)
[![Release](https://img.shields.io/github/v/release/faatimamir/elastic-lens)](https://github.com/faatimamir/elastic-lens/releases)

**A practical Elasticsearch workbench for exploring clusters, managing indices, and working with documents.**

Elastic Lens is a public Python package with a browser-based dashboard. Use the Python API in scripts and services, or launch the dashboard when you want to inspect a cluster interactively.

- **PyPI:** https://pypi.org/project/elastic-lens/
- **Latest release:** https://github.com/faatimamir/elastic-lens/releases/latest
- **License:** [MIT](LICENSE)

## What you can do

- **Explore clusters:** review cluster health, nodes, shards, index counts, document counts, and storage usage.
- **Manage indices:** browse indices, inspect mappings, and remove indices.
- **Search documents:** search across fields or target a mapped field; combine type-aware filters with AND/OR logic.
- **Work with documents:** view, create, edit, and delete JSON documents; bulk-delete selections and export JSON or CSV.
- **Build aggregations:** create terms, date histogram, numeric statistics, and cardinality summaries from mapped fields.
- **Connect multiple clusters:** save connection profiles with credentials encrypted in the local database.
- **Use the Python API:** access cluster health, index operations, document search, and aggregations from Python.

## Quick start

### 1. Install the dashboard

Python 3.10 or newer is required.

```bash
pip install "elastic-lens[dashboard]"
```

### 2. Start Elastic Lens

```bash
elastic-lens serve
```

Open http://127.0.0.1:8000 in your browser.

By default, Elastic Lens connects to Elasticsearch at `http://localhost:9200`. Configure your connection with environment variables or a private `.env` file:

- `ELASTICSEARCH_URL`
- `ELASTICSEARCH_API_KEY`
- `ELASTICSEARCH_USERNAME`
- `ELASTICSEARCH_PASSWORD`

If the default dashboard port is already occupied, the CLI tries the next available port and prints the address to open.

To add another cluster, choose **Add connection** in the dashboard. You can enter the details manually or import a dotenv-style file using **Import .env configuration**. The importer recognizes `ELASTICSEARCH_URL` (also `ELASTICSEARCH_HOSTS`, `ELASTICSEARCH_NODE`, and `ES_URL`), `ELASTICSEARCH_API_KEY`, `ELASTICSEARCH_USERNAME` / `ELASTICSEARCH_USER`, and `ELASTICSEARCH_PASSWORD`. It reads the file locally in your browser, previews the detected settings in the connection form, and never executes or uploads the original file. Review the fields and use **Test connection** before saving.

### 3. Install only the Python library

If you don't need the web dashboard, install the core package:

```bash
pip install elastic-lens
```

Example:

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

## Screenshots

Screenshots of the current dashboard are still to be added. I’m keeping this section empty rather than using mockups or screenshots that don't show the released application. If you'd like to contribute, open an issue or pull request with screenshots of the cluster overview, index explorer, and document table.

## Feature details

### Cluster dashboard and index management

The dashboard summarizes cluster health, node and shard information, index count, document count, and storage. Browse indices from the sidebar or dashboard, inspect their mappings, and manage index contents.

### Search and document operations

Search across all fields or a selected mapped field. Build filters using operators appropriate to text, keyword, numeric, date, and boolean fields. Combine filters with AND or OR, sort results, and paginate through documents.

Documents can be created, edited, and deleted as JSON. Select multiple documents to bulk-delete or export them as JSON or CSV. Bulk actions are limited to 500 document IDs per request.

### Aggregations

The aggregation builder supports terms distributions, date histograms, numeric statistics, and cardinality estimates using mapped fields. Nested-field aggregations are not currently supported.

### Multiple cluster connections

Save multiple Elasticsearch connection profiles and switch the active cluster from the sidebar. Authenticated profiles are encrypted in the local SQLite database.

Authenticated connection profiles are encrypted before they are stored. By default, Elastic Lens automatically creates a persistent key at `./data/elastic-lens.key` (beside the SQLite database) the first time an authenticated profile is saved. You do not need to configure a key manually for a local installation.

For managed deployments, you can provide your own Fernet key through `ELASTIC_LENS_ENCRYPTION_KEY`:

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Keep the key private and persistent. Back up `elastic-lens.key` together with the SQLite database, or back up your configured environment key. Losing or changing the key makes previously saved credentials unreadable.

### BYOK AI agent

Open **AI Agent** in the dashboard to ask questions about the currently selected Elasticsearch cluster. Choose a provider, enter its model ID and API key, optionally set a custom API base URL, test the credentials, and save. Supported provider presets include OpenAI, Claude (Anthropic), Google Gemini, Mistral, OpenRouter, DeepSeek, Groq, xAI, Together AI, Fireworks AI, Cerebras, OpenCode-compatible gateways, and local Ollama. The custom OpenAI-compatible option can connect other compatible gateways and inference services.

Provider API keys are encrypted in the local SQLite database using the same persistent Fernet key as saved Elasticsearch credentials. Keys are never returned by the configuration API. Ollama can be used locally without a key. Model IDs are entered manually because model availability and naming depend on each provider and account.

The first agent version is intentionally read-only. It can inspect cluster health, list indices, read mappings, count documents, inspect index statistics, and run limited document searches. It cannot create, update, or delete indices or documents, or change cluster settings. Prompts and any retrieved Elasticsearch content sent to the agent are processed by the selected AI provider; review that provider's data handling terms before using sensitive cluster data.

Install the dashboard extra to use the agent:

```bash
pip install "elastic-lens[dashboard]"
```

## Requirements and compatibility

- Python 3.10+
- Elasticsearch 8.x or 9.x
- The Python client dependency is constrained to `elasticsearch>=8.0,<10`.

## Run from source

```bash
git clone https://github.com/faatimamir/elastic-lens.git
cd elastic-lens
python -m venv .venv
```

Activate the environment, then install the project with its dashboard and development dependencies:

**Windows PowerShell**
```powershell
.venv\\Scripts\\Activate.ps1
pip install -e ".[dashboard,dev]"
Copy-Item .env.example .env
```

**macOS / Linux**
```bash
source .venv/bin/activate
pip install -e ".[dashboard,dev]"
cp .env.example .env
```

Edit `.env` with your Elasticsearch connection details, then run:

```bash
elastic-lens serve --reload
```

## API documentation

When the dashboard is running:

- Swagger UI: http://127.0.0.1:8000/docs
- ReDoc: http://127.0.0.1:8000/redoc
- OpenAPI schema: http://127.0.0.1:8000/openapi.json

## Tests

```bash
pip install -e ".[dev]"
pytest
```

The GitHub Actions test workflow runs the test suite across Python 3.10, 3.11, and 3.12.

## Safety notes

- Editing a document replaces its complete `_source`; it is not a partial update.
- Deleting documents or indices is permanent.
- System indices (names beginning with `.` or `_`) are not accessible through the API.
- Elastic Lens has no built-in user authentication or role-based access control. Saved connection profiles are shared by anyone who can reach the application. Keep it bound to localhost or place it behind an authenticated, trusted network boundary. Do not expose it directly to the public internet.
- Keep `.env`, the SQLite database, and `ELASTIC_LENS_ENCRYPTION_KEY` private.

## Contributing

Bug reports, feature requests, and pull requests are welcome. Please include reproduction steps for bugs and tests for behavior changes where practical.

Before opening a pull request, run:

```bash
pytest
```

## License

Elastic Lens is licensed under the MIT License. See [LICENSE](LICENSE) for the full license text.

## Project links

- [GitHub repository](https://github.com/faatimamir/elastic-lens)
- [PyPI package](https://pypi.org/project/elastic-lens/)
- [GitHub releases](https://github.com/faatimamir/elastic-lens/releases)
- [Issue tracker](https://github.com/faatimamir/elastic-lens/issues)
