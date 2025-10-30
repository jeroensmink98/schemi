from __future__ import annotations

from typing import TYPE_CHECKING, Any, Dict

from . import register

if TYPE_CHECKING:  # pragma: no cover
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
    if signals.breadcrumb:
        data["breadcrumb"] = signals.breadcrumb
    if signals.keywords:
        data["keywords"] = signals.keywords
    if getattr(signals, "date_created", None):
        data["dateCreated"] = signals.date_created
    if getattr(signals, "date_published", None):
        data["datePublished"] = signals.date_published
    return data


