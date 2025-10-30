## Schemi

Structured-data scraper and generator. This repo contains a scraping layer that discovers sitemaps for a given domain, fetches pages concurrently, detects the most likely schema.org type, and emits JSON-LD. It also exposes a tiny FastAPI endpoint for sitemap discovery.

### Features
- **Sitemap discovery**: Finds sitemap URLs via `robots.txt` and parses them
- **Concurrent fetching**: Async HTTP with tunable concurrency and timeouts
- **Signal extraction**: Parses HTML, JSON-LD, microdata, Open Graph, and page text
- **Type detection**: Heuristics to determine schema.org type (e.g., Article, Product, Recipe, WebPage)
- **JSON-LD generation**: Builds a normalized JSON-LD object per page
- **Optional LLM enrichment**: Enhance fields via an LLM provider (OpenAI)
- **Flexible emission**: Output as NDJSON, array, individual files, or a single bundle file

### Repository structure
- `backend/scrape-layer/`
  - `script.py`: CLI for end-to-end crawl → detect → emit JSON-LD
  - `main.py`: FastAPI app exposing `/sitemap?url=...`
  - `services/`: Fetching, detection, extraction, schema generation, sitemap utilities
  - `docs/EXTENDING_SCHEMAS.md`: How to add/extend schema plugins

### Requirements
- Python 3.13+
- Recommended: [`uv`](https://docs.astral.sh/uv/) for fast, reproducible environments

### Quick start (CLI)
Run the CLI to crawl a site and emit JSON-LD. From the repo root:

```bash
cd backend/scrape-layer
# Install deps
uv sync

# Basic run: discover URLs and print NDJSON to stdout
uv run python script.py example.com

# Limit pages and write one JSON file per page to ./output
uv run python script.py example.com --limit 50 --emit files --output-dir output

# Emit a single bundle file: ./output/example.com.json
uv run python script.py https://example.com --emit bundle --output-dir output

# Tune concurrency/timeout
uv run python script.py example.com --concurrency 12 --timeout 20

# Filter to specific schema types (fallback to WebPage if not allowed)
uv run python script.py example.com --schemas Article,Product

# Enable LLM enrichment (requires OPENAI_API_KEY)
uv run python script.py example.com --llm openai --model gpt-4o-mini --llm-webpage
```

Key options (see `uv run python script.py --help`):
- `--limit`: cap the number of URLs processed (0 = unlimited)
- `--concurrency`: concurrent fetches
- `--timeout`: HTTP timeout seconds
- `--emit`: `ndjson` | `array` | `files` | `bundle`
- `--output-dir`: target directory for `files`/`bundle`
- `--cache`: `none` | `memory` | `disk` | `both` (see also `--cache-ttl`, `--cache-dir`)
- `--schema-paths`: colon-separated directories with extra schema plugins
- `--schemas`: comma-separated allowed schema types
- `--llm`: `off` | `openai` and `--model` to select model
- `--llm-webpage`: include LLM enrichment for WebPage fields

Environment variables:
- `OPENAI_API_KEY` when using `--llm openai`

### Quick start (API)
Run the FastAPI app for sitemap discovery:

```bash
cd backend/scrape-layer
uv sync
uv run fastapi dev main.py  # hot-reload for local development

# Or run without reload
# uv run fastapi run main.py --port 8000
```

Endpoints:
- `GET /` → health check
- `GET /sitemap?url={https://example.com}` → returns discovered URLs

### Development
- Code lives under `backend/scrape-layer/services/` (fetch, extract, detect, schema_gen, sitemap)
- See `docs/EXTENDING_SCHEMAS.md` to add new schema types or override generation

### License
TBD


