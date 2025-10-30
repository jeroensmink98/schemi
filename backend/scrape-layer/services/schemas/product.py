from __future__ import annotations

from typing import TYPE_CHECKING, Any, Dict

from . import register

if TYPE_CHECKING:  # pragma: no cover
    from services.extract import ExtractedSignals


@register("Product")
def build_product(signals: "ExtractedSignals") -> Dict[str, Any]:
    data: Dict[str, Any] = {
        "@context": "https://schema.org",
        "@type": "Product",
        "url": signals.canonical or signals.url,
    }
    if signals.title:
        data["name"] = signals.title
    if signals.description:
        data["description"] = signals.description
    return data


