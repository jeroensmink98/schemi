## Extending Schemas (Adding/Overriding Properties)

This guide shows how to add new properties to the generated Schema.org JSON-LD. You can:

- Extend an existing builder (quickest)
- Override a builder via a plugin (no core edits)
- Add new source signals when data isn’t extracted yet

Key modules involved:

- `services/extract.py`: Produces `ExtractedSignals` from HTML
- `services/schemas/*.py`: Small builder functions that map `signals` → JSON-LD
- `services/schema_gen.py`: Loads plugins and selects the appropriate builder; falls back to `WebPage`

### 1) Extend an existing builder (quickest)

Edit the appropriate builder in `services/schemas/` and map additional properties using existing `signals` fields.

Example: enrich `WebPage` with image, keywords, and breadcrumb.

```python
# services/schemas/webpage.py
from __future__ import annotations
from typing import TYPE_CHECKING, Any, Dict
from . import register

if TYPE_CHECKING:
    from services.extract import ExtractedSignals

@register("WebPage")
def build_webpage(signals: "ExtractedSignals") -> Dict[str, Any]:
    data: Dict[str, Any] = {
        "@context": "https://schema.org",
        "@type": "WebPage",
        "url": signals.canonical or signals.url,
    }
    if signals.title:
        data["name"] = signals.title
    if signals.description:
        data["description"] = signals.description
    if signals.language:
        data["inLanguage"] = signals.language.replace("_", "-")

    # New mappings using existing signals
    image = signals.og.get("og:image") or signals.twitter.get("twitter:image")
    if image:
        data["primaryImageOfPage"] = image
        data.setdefault("image", image)
    if signals.keywords:
        data["keywords"] = signals.keywords
    if signals.breadcrumb:
        data["breadcrumb"] = signals.breadcrumb
    if signals.date_created:
        data["dateCreated"] = signals.date_created
    if signals.date_published:
        data["datePublished"] = signals.date_published

    return data
```

Tip: many useful inputs already exist on `signals`:

- `signals.title`, `signals.description`, `signals.language`, `signals.canonical`
- `signals.og` (e.g., `og:image`, `og:site_name`, `og:locale`)
- `signals.twitter` (e.g., `twitter:image`)
- `signals.jsonld`, `signals.microdata`, `signals.rdfa`, `signals.mf2`
- `signals.keywords`, `signals.headings`, `signals.breadcrumb`
- `signals.date_created`, `signals.date_published`

### 2) Override with a plugin (no core edits)

Create a plugin module that registers the same `@type` to override a built-in builder. Load it with `--schema-paths`.

```python
# plugins/webpage_ext.py
from services.schemas import register

@register("WebPage")  # Overrides the built-in WebPage builder when loaded later
def build_webpage(signals):
    data = {
        "@context": "https://schema.org",
        "@type": "WebPage",
        "url": signals.canonical or signals.url,
    }
    if signals.title:
        data["name"] = signals.title
    if signals.description:
        data["description"] = signals.description

    # Example enrichments
    site_name = signals.og.get("og:site_name")
    if site_name:
        data["publisher"] = {"@type": "Organization", "name": site_name}

    image = signals.og.get("og:image") or signals.twitter.get("twitter:image")
    if image:
        data["primaryImageOfPage"] = image

    # Reuse existing page JSON-LD as mainEntity when available
    for item in signals.jsonld:
        if item.get("@type") in ("Article", "Product", "Event"):
            data["mainEntity"] = item
            break

    return data
```

Run with your plugin directory:

```bash
python script.py example.com --schema-paths ./plugins --schemas WebPage --emit bundle
```

You can also set `SCHEMI_SCHEMA_PATHS=./plugins` in the environment to auto-load.

### 3) Add new source signals (when data isn’t available yet)

If the value you need isn’t present on `ExtractedSignals`, add new fields and populate them in `extract_signals()`.

```python
# services/extract.py
from dataclasses import dataclass
from typing import Optional

@dataclass
class ExtractedSignals:
    # existing fields ...
    author_name: Optional[str] = None
    date_published: Optional[str] = None

def extract_signals(html: str, url: str) -> ExtractedSignals:
    # ... existing parsing ...
    author_name = None
    date_published = None

    # Prefer existing JSON-LD on the page
    for item in jsonld:
        t = item.get("@type")
        if t in ("Article", "NewsArticle", "BlogPosting"):
            author = item.get("author")
            if isinstance(author, dict):
                author_name = author.get("name") or author_name
            elif isinstance(author, list) and author:
                first = author[0]
                if isinstance(first, dict):
                    author_name = first.get("name") or author_name
            date_published = item.get("datePublished") or date_published

    # Optionally fallback to meta tags (BeautifulSoup)
    # e.g. <meta name="author" content="..."> or
    #      <meta property="article:published_time" content="...">

    signals = ExtractedSignals(
        # ... existing assignments ...
        author_name=author_name,
        date_published=date_published,
    )
    return signals
```

Then consume the new signals inside a builder:

```python
# services/schemas/article.py
from services.schemas import register

@register("Article")
def build_article(signals):
    data = {
        "@context": "https://schema.org",
        "@type": "Article",
        "mainEntityOfPage": signals.canonical or signals.url,
    }
    if signals.title:
        data["headline"] = signals.title
    if signals.description:
        data["description"] = signals.description
    if getattr(signals, "author_name", None):
        data["author"] = {"@type": "Person", "name": signals.author_name}
    if getattr(signals, "date_published", None):
        data["datePublished"] = signals.date_published
    return data
```

### 4) Choosing the right approach

- Only mapping a new property from already-available inputs? Extend the builder.
- Need different mapping without touching core? Write a plugin and pass `--schema-paths`.
- Need an input the extractor doesn’t produce? Extend `ExtractedSignals` and `extract_signals()`.

### 5) CLI usage and validation

```bash
# Build only WebPage using your plugin and emit a single JSON bundle
python script.py example.com --schema-paths ./plugins --schemas WebPage --emit bundle

# Enable LLM enrichment for WebPage (optional)
OPENAI_API_KEY=sk-... python script.py example.com --llm openai --llm-webpage --emit bundle
```

Validate output with the [Schema Markup Validator](https://validator.schema.org).

### 6) How builders are discovered

- Built-in builders are auto-discovered from `services/schemas/` via the `@register("Type")` decorator.
- Extra plugin directories can be supplied via:
  - CLI: `--schema-paths ./plugins[:./more]`
  - Env: `SCHEMI_SCHEMA_PATHS=./plugins:./more`
- When multiple builders register the same `@type`, the later-loaded one takes precedence (plugins can override built-ins).

### 7) LLM enrichment behavior

- If `--llm openai --llm-webpage` is enabled, `WebPage` enrichment asks the model for a curated set of fields (e.g., `breadcrumb`, `keywords`, `mainEntity`, `primaryImageOfPage`) and merges non-empty values into the base.
- Custom builders can output any valid Schema.org properties—LLM limits do not apply to manual builders.

### 8) Best practices

- Prefer evidence-based values derived from the page to avoid policy issues with search engines.
- Use ISO-8601 for dates (e.g., `datePublished`).
- Reuse existing structured data from the page when possible (`signals.jsonld`).
- Keep builders small and focused; add a new plugin if you need site-specific behavior.


