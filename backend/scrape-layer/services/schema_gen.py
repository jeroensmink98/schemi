from __future__ import annotations

import json
import logging
import os
from typing import Any, Dict, List, Optional, Sequence

from .extract import ExtractedSignals
from .schemas import build as build_from_registry, load_plugins

_extra_schema_paths: list[str] = []
logger = logging.getLogger(__name__)


def configure_schema_plugins(paths: Sequence[str] | None) -> None:
    """Configure additional directories to search for schema builders."""

    global _extra_schema_paths
    _extra_schema_paths = [p for p in (paths or []) if p]


def _fallback_webpage(signals: ExtractedSignals) -> Dict[str, Any]:
    data: Dict[str, Any] = {
        "@context": "https://schema.org",
        "@type": "WebPage",
        "url": signals.canonical or signals.url,
    }
    if signals.title:
        data["name"] = signals.title
    if signals.description:
        data["description"] = signals.description
    return data


def _gather_plugin_paths() -> list[str]:
    env_paths = os.getenv("SCHEMI_SCHEMA_PATHS", "")
    env_list = [p for p in env_paths.split(":") if p]
    return env_list + _extra_schema_paths


def build_jsonld(signals: ExtractedSignals, ctype: str) -> Dict[str, Any]:
    load_plugins(_gather_plugin_paths())

    schema = build_from_registry(ctype, signals)
    if schema is not None:
        return schema

    if ctype != "WebPage":
        fallback_registered = build_from_registry("WebPage", signals)
        if fallback_registered is not None:
            return fallback_registered

    return _fallback_webpage(signals)


async def llm_enhance_jsonld(
    base: Dict[str, Any],
    signals: ExtractedSignals,
    *,
    provider: str,
    model: str,
    webpage_enrichment: bool = False,
) -> Dict[str, Any]:
    """Optional LLM enhancer. Returns enriched JSON-LD or the original base."""

    provider = (provider or "").lower()
    if provider != "openai":
        return base

    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        logger.debug("LLM enhancement skipped: OPENAI_API_KEY not configured")
        return base

    try:
        import aiohttp
    except Exception as exc:  # pragma: no cover
        logger.warning("LLM enhancement unavailable: %s", exc)
        return base

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    try:
        async with aiohttp.ClientSession(headers=headers) as session:
            if webpage_enrichment and (base.get("@type") == "WebPage"):
                response = await _llm_generate_webpage(session, model, signals, base)
                if response:
                    logger.debug("Applied LLM WebPage enrichment for %s", signals.url)
                    return _merge_jsonld(base, response)

            # Fallback to generic enhancement if no specialized response
            response = await _llm_generic(session, model, signals, base)
            if response:
                logger.debug("Applied generic LLM enhancement for %s", signals.url)
                return _merge_jsonld(base, response)
    except Exception as exc:  # pragma: no cover
        logger.warning("LLM enhancement failed: %s", exc)

    return base


def _merge_jsonld(base: Dict[str, Any], updates: Dict[str, Any]) -> Dict[str, Any]:
    merged = dict(base)
    for key, value in updates.items():
        if value in (None, "", [], {}):
            continue
        if key in ("@context", "@type"):
            continue
        current = merged.get(key)
        if current in (None, "", [], {}):
            merged[key] = value
            continue
        # Merge dictionaries recursively for nested objects
        if isinstance(current, dict) and isinstance(value, dict):
            merged[key] = _merge_jsonld(current, value)
        else:
            merged[key] = value
    return merged


async def _llm_generic(session, model: str, signals: ExtractedSignals, base: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    messages = [
        {"role": "system", "content": "Return only strict JSON with schema.org JSON-LD."},
        {
            "role": "user",
            "content": (
                "You are a schema.org expert. Improve the provided JSON-LD object conservatively. "
                "Fill missing keys when the signals clearly imply them."
            ),
        },
        {
            "role": "user",
            "content": json.dumps(
                {
                    "url": signals.url,
                    "title": signals.title,
                    "description": signals.description,
                    "excerpt": (signals.text_excerpt or "")[:800],
                },
                ensure_ascii=False,
            ),
        },
        {"role": "user", "content": json.dumps(base, ensure_ascii=False)},
    ]

    return await _openai_chat(session, model, messages)


async def _llm_generate_webpage(
    session,
    model: str,
    signals: ExtractedSignals,
    base: Dict[str, Any],
) -> Optional[Dict[str, Any]]:
    allowed_fields = [
        "name",
        "description",
        "url",
        "inLanguage",
        "breadcrumb",
        "keywords",
        "mainEntity",
        "mainEntityOfPage",
        "primaryImageOfPage",
        "image",
        "relatedLink",
        "datePublished",
        "dateModified",
        "lastReviewed",
        "publisher",
        "about",
        "mentions",
        "potentialAction",
    ]

    context = {
        "url": signals.url,
        "canonical": signals.canonical,
        "language": signals.language,
        "title": signals.title,
        "description": signals.description,
        "breadcrumb": signals.breadcrumb,
        "keywords": signals.keywords,
        "headings": signals.headings,
        "text_excerpt": (signals.text_excerpt or "")[:1500],
        "open_graph": signals.og,
        "twitter": signals.twitter,
        "existing_jsonld": signals.jsonld,
        "microdata": signals.microdata,
    }

    instructions = (
        "Using the page signals, produce a schema.org WebPage object. "
        "Set @context to https://schema.org and @type to WebPage. "
        "Only include keys from this list when you have evidence: "
        f"{', '.join(allowed_fields)}. "
        "Prefer values extracted from signals; omit keys if the value is unknown. "
        "Use ISO-8601 dates. For mainEntity, reuse structured data (Article/Product/etc.) when present."
    )

    messages = [
        {
            "role": "system",
            "content": "You are a schema.org expert following https://schema.org/WebPage.",
        },
        {"role": "user", "content": instructions},
        {
            "role": "user",
            "content": "Page signals:\n" + json.dumps(context, ensure_ascii=False),
        },
        {
            "role": "user",
            "content": "Base JSON-LD:\n" + json.dumps(base, ensure_ascii=False),
        },
    ]

    response = await _openai_chat(
        session,
        model,
        messages,
        response_format={"type": "json_object"},
    )

    if not response:
        return None

    response.setdefault("@type", "WebPage")
    response.setdefault("@context", "https://schema.org")
    # Remove disallowed fields
    filtered = {k: v for k, v in response.items() if k in allowed_fields or k in {"@context", "@type"}}
    filtered.setdefault("url", base.get("url") or signals.canonical or signals.url)
    return filtered


async def _openai_chat(
    session,
    model: str,
    messages: List[Dict[str, Any]],
    response_format: Optional[Dict[str, Any]] = None,
) -> Optional[Dict[str, Any]]:
    body: Dict[str, Any] = {
        "model": model or "gpt-4o-mini",
        "messages": messages,
    }
    if response_format:
        body["response_format"] = response_format

    async with session.post("https://api.openai.com/v1/chat/completions", json=body, timeout=30) as resp:
        if resp.status != 200:
            text = await resp.text()
            logger.warning("OpenAI API error %s: %s", resp.status, text[:200])
            return None
        data = await resp.json()
        content = data.get("choices", [{}])[0].get("message", {}).get("content")
        if not content:
            return None
        try:
            return json.loads(content)
        except Exception:
            logger.debug("OpenAI response not JSON: %s", content)
            return None


