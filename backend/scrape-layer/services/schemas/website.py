from __future__ import annotations

from typing import TYPE_CHECKING, Any, Dict

from . import register

if TYPE_CHECKING:  # pragma: no cover
    from services.extract import ExtractedSignals


@register("WebSite")
def build_website(signals: "ExtractedSignals") -> Dict[str, Any]:
    url = signals.canonical or signals.og.get("og:url") or signals.url
    name = signals.og.get("og:site_name") or signals.title

    data: Dict[str, Any] = {
        "@context": "https://schema.org",
        "@type": "WebSite",
        "url": url,
    }
    if name:
        data["name"] = name
    if signals.description:
        data["description"] = signals.description

    image = signals.og.get("og:image") or signals.twitter.get("twitter:image")
    if image:
        data["image"] = image

    locale = signals.og.get("og:locale")
    if locale:
        data["inLanguage"] = locale.replace("_", "-")

    if signals.title and name and signals.title != name:
        data["alternateName"] = signals.title

    # Future enhancement: derive potentialAction SearchAction when search URL is detected.
    return data


