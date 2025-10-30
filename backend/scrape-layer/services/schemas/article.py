from __future__ import annotations

from typing import TYPE_CHECKING, Any, Dict

from . import register

if TYPE_CHECKING:  # pragma: no cover
    from services.extract import ExtractedSignals


@register("Article")
def build_article(signals: "ExtractedSignals") -> Dict[str, Any]:
    data: Dict[str, Any] = {
        "@context": "https://schema.org",
        "@type": "Article",
        "mainEntityOfPage": signals.canonical or signals.url,
    }
    if signals.title:
        data["headline"] = signals.title
    if signals.description:
        data["description"] = signals.description
    return data


