# Fast API

Local development:

```bash
uv run fastapi dev
```

## Sitemap & Schema Script

The CLI script at `script.py` discovers sitemaps, fetches pages, and emits JSON-LD per URL.

### Setup

```bash
uv venv
. .venv/bin/activate
uv sync
```

Optionally create a `.env` file for LLM support:

```bash
echo 'OPENAI_API_KEY=sk-...' >> .env
```

### Basic usage

```bash
python script.py example.com --emit ndjson
```

### Useful flags

- `--limit`: cap number of URLs processed
- `--concurrency`: concurrent fetches (default 8)
- `--emit`: `ndjson`, `array`, `files`, or `bundle`
- `--cache`: `none`, `memory`, `disk`, or `both`
- `--cache-ttl` / `--cache-dir`: cache configuration
- `--llm` / `--model`: enable LLM enhancement (`openai` currently)
- `--llm-webpage`: request LLM enrichment for Schema.org WebPage fields
- `--schema-paths`: colon-separated directories for extra schema plugins
- `--schemas`: comma-separated list of allowed schema types

### Examples

Emit a bundle JSON for the domain with in-memory cache:

```bash
python script.py https://example.com --emit bundle --cache memory
```

Enable OpenAI enhancements and save individual files:

```bash
OPENAI_API_KEY=sk-... python script.py example.com --emit files --llm openai --model gpt-4o-mini
```

Enrich WebPage output with breadcrumb/keywords/mainEntity suggestions via LLM:

```bash
OPENAI_API_KEY=sk-... python script.py example.com --llm openai --llm-webpage --emit bundle
```

Load additional schema builders from a plugins directory:

```bash
python script.py example.com --schema-paths ./plugins --schemas Article,Product
```

### Authoring schema plugins

Drop a Python file into `services/schemas/` (or any directory supplied to `--schema-paths`) and register a builder:

```python
# plugins/website.py
from services.schemas import register

@register("WebSite")
def build_website(signals):
    return {
        "@context": "https://schema.org",
        "@type": "WebSite",
        "url": signals.canonical or signals.url,
        "name": signals.title,
    }
```

Builders receive an `ExtractedSignals` instance and must return JSON-serialisable dicts. Reference the WebSite schema for supported fields: [https://schema.org/WebSite](https://schema.org/WebSite).

When `--llm-webpage` is enabled, the generator prompts the LLM to populate additional properties from the WebPage spec (e.g., `breadcrumb`, `keywords`, `mainEntity`, `primaryImageOfPage`) using the extracted signals. Refer to [https://schema.org/WebPage](https://schema.org/WebPage) for the full property list.