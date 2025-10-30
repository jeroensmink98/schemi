#!/usr/bin/env python3
"""
Sitemap + JSON-LD generation script.

Flow:
1. User supplies URL/domain
2. Search robots.txt for sitemap(s)
3. Fetch and parse sitemap.xml(s)
4. Collect and deduplicate URLs
5. Fetch pages concurrently, detect type, generate JSON-LD
"""

import asyncio
import json
import os
import sys
from pathlib import Path
from urllib.parse import urlparse
import argparse
from dotenv import load_dotenv
import re

from services import discover_sitemap
from services.fetch import fetch_html
from services.extract import extract_signals
from services.detect import detect_type
from services.schema_gen import build_jsonld, llm_enhance_jsonld, configure_schema_plugins
from services.fetch import configure_cache


def normalize_url(url: str) -> str:
    """Normalize URL to ensure it has a scheme."""
    parsed = urlparse(url)
    if not parsed.scheme:
        return f"https://{url}"
    return url


async def main():
    # Load environment variables from .env if present
    load_dotenv()
    parser = argparse.ArgumentParser(description="Discover sitemaps and generate JSON-LD for pages.")
    parser.add_argument("domain", help="Domain or URL, e.g., example.com or https://example.com")
    parser.add_argument("--limit", type=int, default=0, help="Limit number of URLs processed (0 = no limit)")
    parser.add_argument("--concurrency", type=int, default=8, help="Concurrent fetches")
    parser.add_argument("--timeout", type=float, default=15.0, help="HTTP timeout seconds")
    parser.add_argument("--emit", choices=["ndjson", "files", "array", "bundle"], default="ndjson", help="Output format (bundle writes a single domain file)")
    parser.add_argument("--output-dir", default="output", help="Directory for files emission")
    parser.add_argument("--llm", choices=["off", "openai"], default="off", help="LLM provider")
    parser.add_argument("--model", default="gpt-4o-mini", help="LLM model name if enabled")
    parser.add_argument("--cache", choices=["none", "memory", "disk", "both"], default="memory", help="Caching mode")
    parser.add_argument("--cache-ttl", type=float, default=3600.0, help="Cache TTL seconds")
    parser.add_argument("--cache-dir", default=".cache", help="Directory for disk cache")
    parser.add_argument("--schema-paths", default="", help="Colon-separated list of extra schema plugin directories")
    parser.add_argument("--schemas", default="", help="Comma-separated list of schema types to allow (default: all)")
    parser.add_argument("--llm-webpage", action="store_true", help="Use LLM to enrich schema.org WebPage fields")

    args = parser.parse_args()

    user_input = args.domain
    url = normalize_url(user_input)
    # Configure caching
    mem_ttl = args.cache_ttl if args.cache in ("memory", "both") else 0.0
    disk_ttl = args.cache_ttl if args.cache in ("disk", "both") else 0.0
    disk_dir = args.cache_dir if args.cache in ("disk", "both") else None
    configure_cache(memory_ttl=mem_ttl, disk_dir=disk_dir, disk_ttl=disk_ttl)

    schema_paths = [p.strip() for p in args.schema_paths.split(":") if p.strip()]
    configure_schema_plugins(schema_paths)

    allowed_types = {s.strip() for s in args.schemas.split(",") if s.strip()}
    
    print(f"Discovering sitemaps for: {url}")
    print("=" * 60)
    
    # Step 1: robots.txt → find sitemap(s)
    print("\n[1/5] Checking robots.txt for sitemap URLs...")

    # Step 2/3/4: Discover sitemap URLs, deduplicate
    print("[2/5] Fetching and parsing sitemap(s)...")
    try:
        urls = await discover_sitemap(url)
    except Exception as e:
        print(f"\nError discovering sitemap(s): {e}", file=sys.stderr)
        sys.exit(1)

    if args.limit and len(urls) > args.limit:
        urls = urls[: args.limit]

    print(f"[3/5] Collected {len(urls)} URLs to process")

    # Step 5: Fetch pages concurrently and generate JSON-LD
    print("[4/5] Fetching pages and generating JSON-LD...")
    sem = asyncio.Semaphore(max(1, args.concurrency))

    async def process_url(page_url: str) -> dict | None:
        async with sem:
            status, html, _ = await fetch_html(page_url, timeout=args.timeout)
            if status != 200 or not html:
                return None
            signals = extract_signals(html, page_url)
            ctype = detect_type(signals)
            if allowed_types and ctype not in allowed_types:
                ctype = "WebPage"
            jsonld_obj = build_jsonld(signals, ctype)
            if args.llm != "off":
                jsonld_obj = await llm_enhance_jsonld(
                    jsonld_obj,
                    signals,
                    provider=args.llm,
                    model=args.model,
                    webpage_enrichment=args.llm_webpage,
                )
            return {"url": page_url, "type": ctype, "jsonld": jsonld_obj}

    results = await asyncio.gather(*[process_url(u) for u in urls], return_exceptions=False)
    items = [r for r in results if isinstance(r, dict)]

    print(f"[5/5] Emitting {len(items)} items as {args.emit}")

    if args.emit == "ndjson":
        for item in items:
            print(json.dumps(item, ensure_ascii=False))
    elif args.emit == "array":
        print(json.dumps(items, ensure_ascii=False))
    elif args.emit == "bundle":
        out_dir = Path(args.output_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        host = urlparse(url).netloc or urlparse(url).path
        host = host.split(":")[0]
        safe = re.sub(r"[^a-zA-Z0-9._-]", "_", host) or "site"
        bundle_path = out_dir / f"{safe}.json"
        with bundle_path.open("w", encoding="utf-8") as f:
            f.write(json.dumps(items, ensure_ascii=False, indent=2))
        print(f"Wrote bundle file: {bundle_path}")
    else:  # files
        out_dir = Path(args.output_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        for item in items:
            safe_name = (
                item["url"].replace("https://", "").replace("http://", "").replace("/", "_").replace("?", "_")
            )
            p = out_dir / f"{safe_name}.json"
            with p.open("w", encoding="utf-8") as f:
                f.write(json.dumps(item, ensure_ascii=False, indent=2))
        print(f"Wrote {len(items)} files to {out_dir}")


if __name__ == "__main__":
    asyncio.run(main())

