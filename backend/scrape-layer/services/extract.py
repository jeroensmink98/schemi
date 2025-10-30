from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional

import re

from bs4 import BeautifulSoup
from readability import Document
import extruct
from w3lib.html import get_base_url


@dataclass
class ExtractedSignals:
    url: str
    title: Optional[str]
    description: Optional[str]
    canonical: Optional[str]
    og: Dict[str, str]
    twitter: Dict[str, str]
    text_excerpt: Optional[str]
    jsonld: List[Dict[str, Any]]
    microdata: List[Dict[str, Any]]
    rdfa: List[Dict[str, Any]]
    mf2: Dict[str, Any]
    language: Optional[str]
    keywords: List[str]
    headings: List[str]
    breadcrumb: Optional[str]
    date_published: Optional[str] = None
    date_created: Optional[str] = None


def _text_excerpt(html: str, max_chars: int = 1200) -> str:
    try:
        doc = Document(html)
        summary_html = doc.summary(html_partial=True)
        soup = BeautifulSoup(summary_html, "lxml")
        text = soup.get_text(separator=" ", strip=True)
        return text[:max_chars]
    except Exception:
        soup = BeautifulSoup(html, "lxml")
        text = soup.get_text(separator=" ", strip=True)
        return text[:max_chars]


def extract_signals(html: str, url: str) -> ExtractedSignals:
    soup = BeautifulSoup(html, "lxml")

    # Basic signals
    html_tag = soup.find("html")
    language = None
    if html_tag and html_tag.get("lang"):
        language = html_tag["lang"].strip()

    title_el = soup.find("title")
    title = title_el.get_text(strip=True) if title_el else None
    description = None
    desc_el = soup.find("meta", attrs={"name": "description"})
    if desc_el and desc_el.get("content"):
        description = desc_el["content"].strip()

    canonical = None
    canon_el = soup.find("link", rel=lambda v: v and "canonical" in v)
    if canon_el and canon_el.get("href"):
        canonical = canon_el["href"].strip()

    # Open Graph / Twitter
    og: Dict[str, str] = {}
    for m in soup.find_all("meta", property=True):
        prop = m.get("property", "").strip().lower()
        if prop.startswith("og:") and m.get("content"):
            og[prop] = m["content"].strip()

    twitter: Dict[str, str] = {}
    for m in soup.find_all("meta", attrs={"name": True, "content": True}):
        name = m.get("name", "").strip().lower()
        if name.startswith("twitter:"):
            twitter[name] = m["content"].strip()

    keywords: List[str] = []
    keywords_meta = soup.find("meta", attrs={"name": re.compile("^keywords$", re.I)})
    if keywords_meta and keywords_meta.get("content"):
        keywords = [kw.strip() for kw in keywords_meta["content"].split(",") if kw.strip()]

    # Headings (limit to top 10 h1-h3)
    headings: List[str] = []
    for heading in soup.find_all(["h1", "h2", "h3"], limit=10):
        text = heading.get_text(" ", strip=True)
        if text:
            headings.append(text)

    # Breadcrumb detection: look for common patterns
    breadcrumb = None
    breadcrumb_selectors = [
        "nav.breadcrumb",
        "nav[aria-label*='breadcrumb']",
        "nav[aria-label*='Breadcrumb']",
        "ol.breadcrumb",
        "ul.breadcrumb",
        "div.breadcrumb",
    ]
    for selector in breadcrumb_selectors:
        el = soup.select_one(selector)
        if el:
            text = el.get_text(" > ", strip=True)
            if text:
                breadcrumb = text
                break

    if breadcrumb is None:
        breadcrumb_candidate = soup.find(attrs={"class": lambda c: c and "breadcrumb" in c})
        if breadcrumb_candidate:
            text = breadcrumb_candidate.get_text(" > ", strip=True)
            if text:
                breadcrumb = text

    # Structured data via extruct
    base_url = get_base_url(html, url)
    metadata = extruct.extract(html, base_url=base_url, syntaxes=["json-ld", "microdata", "rdfa", "microformat"])
    jsonld = metadata.get("json-ld", []) or []
    microdata = metadata.get("microdata", []) or []
    rdfa = metadata.get("rdfa", []) or []
    mf2 = metadata.get("microformat", {}) or {}

    def _normalize_date(value: Any) -> Optional[str]:
        if not value:
            return None
        if isinstance(value, str):
            value = value.strip()
            return value or None
        if isinstance(value, list):
            for item in value:
                normalized = _normalize_date(item)
                if normalized:
                    return normalized
            return None
        if isinstance(value, dict):
            for key in ("@value", "value", "text", "content"):
                if key in value:
                    normalized = _normalize_date(value[key])
                    if normalized:
                        return normalized
            return None
        return None

    date_published: Optional[str] = None
    date_created: Optional[str] = None

    for item in jsonld:
        if not isinstance(item, dict):
            continue
        date_published = date_published or _normalize_date(item.get("datePublished"))
        date_created = date_created or _normalize_date(item.get("dateCreated"))

    for item in microdata:
        if not isinstance(item, dict):
            continue
        props = item.get("properties")
        if isinstance(props, dict):
            date_published = date_published or _normalize_date(props.get("datePublished"))
            date_created = date_created or _normalize_date(props.get("dateCreated"))

    for item in rdfa:
        if not isinstance(item, dict):
            continue
        date_published = date_published or _normalize_date(item.get("datePublished"))
        date_created = date_created or _normalize_date(item.get("dateCreated"))

    meta_published_keys = {
        "article:published_time",
        "og:published_time",
        "datepublished",
        "date.published",
        "dc.date",
        "dc.date.issued",
        "publication_date",
        "publishdate",
        "publish_date",
        "pubdate",
        "date_published",
        "releasedate",
    }
    meta_created_keys = {
        "article:created_time",
        "datecreated",
        "date_created",
        "created",
        "created_at",
        "dc.date.created",
        "dc.created",
    }

    for meta in soup.find_all("meta"):
        content = meta.get("content")
        if not content:
            continue
        key = (
            meta.get("property")
            or meta.get("name")
            or meta.get("itemprop")
            or ""
        ).strip().lower()
        if key in meta_published_keys:
            date_published = date_published or content.strip()
        elif key in meta_created_keys:
            date_created = date_created or content.strip()

    if not date_published:
        for time_tag in soup.find_all("time"):
            datetime_attr = time_tag.get("datetime")
            if datetime_attr:
                candidate = datetime_attr.strip()
                if candidate:
                    date_published = candidate
                    break

    if not date_created:
        date_created = date_published

    excerpt = _text_excerpt(html)

    return ExtractedSignals(
        url=url,
        title=title,
        description=description,
        canonical=canonical,
        og=og,
        twitter=twitter,
        text_excerpt=excerpt,
        jsonld=jsonld,
        microdata=microdata,
        rdfa=rdfa,
        mf2=mf2,
        language=language,
        keywords=keywords,
        headings=headings,
        breadcrumb=breadcrumb,
        date_published=date_published,
        date_created=date_created,
    )


