from __future__ import annotations

from typing import Any, Dict, List, Optional

from .extract import ExtractedSignals


def _from_existing_jsonld(jsonld: List[Dict[str, Any]]) -> Optional[str]:
    for item in jsonld:
        t = item.get("@type")
        if isinstance(t, list) and t:
            return str(t[0])
        if isinstance(t, str):
            return t
    return None


def _from_og(og: Dict[str, str]) -> Optional[str]:
    og_type = og.get("og:type")
    if not og_type:
        return None
    mapping = {
        "article": "Article",
        "product": "Product",
        "event": "Event",
        "website": "WebPage",
        "profile": "Profile",
        "video": "VideoObject",
    }
    return mapping.get(og_type.lower())


def _heuristics(signals: ExtractedSignals) -> str:
    text = (signals.text_excerpt or "").lower()
    # Very light heuristics
    if any(k in text for k in ["ingredients", "preheat oven", "servings"]):
        return "Recipe"
    if any(k in text for k in ["author", "by ", "minutes read", "published", "updated"]):
        return "Article"
    if any(k in text for k in ["add to cart", "price", "sku", "in stock"]):
        return "Product"
    if any(k in text for k in ["event", "tickets", "venue", "doors open"]):
        return "Event"
    return "WebPage"


def detect_type(signals: ExtractedSignals) -> str:
    return (
        _from_existing_jsonld(signals.jsonld)
        or _from_og(signals.og)
        or _heuristics(signals)
    )


