from __future__ import annotations

from urllib.parse import urljoin
import asyncio
from bs4 import BeautifulSoup
from .fetch import fetch_html


async def _fetch_text(url: str, timeout: float = 15.0) -> str | None:
    status, text, _ = await fetch_html(url, timeout=timeout)
    if status == 200 and text:
        return text
    return None


def _extract_locs_from_urlset(soup: BeautifulSoup) -> list[str]:
    # Namespace-agnostic: BeautifulSoup with "xml" allows tag name matching regardless of namespaces
    return [loc.get_text(strip=True) for loc in soup.find_all("loc") if loc.get_text(strip=True)]


def _is_sitemapindex(soup: BeautifulSoup) -> bool:
    return soup.find("sitemapindex") is not None


def _is_urlset(soup: BeautifulSoup) -> bool:
    return soup.find("urlset") is not None


def _extract_child_sitemaps(soup: BeautifulSoup) -> list[str]:
    # In sitemapindex, child sitemaps are under <sitemap><loc>...</loc></sitemap>
    return [loc.get_text(strip=True) for loc in soup.find_all("loc") if loc.get_text(strip=True)]


async def _parse_sitemap_url(sitemap_url: str) -> list[str]:
    text = await _fetch_text(sitemap_url)
    if not text:
        return []
    soup = BeautifulSoup(text, "xml")
    if _is_urlset(soup):
        return _extract_locs_from_urlset(soup)
    if _is_sitemapindex(soup):
        child_urls = _extract_child_sitemaps(soup)
        if not child_urls:
            return []
        results = await asyncio.gather(*[_parse_sitemap_url(child) for child in child_urls], return_exceptions=True)
        urls: list[str] = []
        for r in results:
            if isinstance(r, list):
                urls.extend(r)
        return urls
    return _extract_locs_from_urlset(soup)


async def _parse_robots_txt(robots_txt_url: str) -> list[str]:
    """Extract sitemap URLs from robots.txt file."""
    text = await _fetch_text(robots_txt_url)
    if not text:
        return []
    
    sitemap_urls: list[str] = []
    for line in text.splitlines():
        line = line.strip()
        # Robots.txt format: Sitemap: <url>
        if line.lower().startswith("sitemap:"):
            sitemap_url = line.split(":", 1)[1].strip()
            if sitemap_url:
                sitemap_urls.append(sitemap_url)
    
    return sitemap_urls


async def discover_sitemaps_from_robots(url: str) -> list[str]:
    """Discover sitemap URLs from robots.txt."""
    robots_txt_url = urljoin(url, "robots.txt")
    return await _parse_robots_txt(robots_txt_url)


async def discover_sitemap(url: str) -> list[str]:
    """
    Discover and parse sitemap(s) for a given domain.
    First checks robots.txt for sitemap URLs, then falls back to sitemap.xml.
    """
    # Step 1: Check robots.txt for sitemap URLs
    sitemap_urls = await discover_sitemaps_from_robots(url)
    
    # Step 2: If no sitemaps found in robots.txt, try default sitemap.xml
    if not sitemap_urls:
        default_sitemap = urljoin(url, "sitemap.xml")
        sitemap_urls = [default_sitemap]
    
    # Step 3: Parse all discovered sitemaps
    all_urls: list[str] = []
    results = await asyncio.gather(*[_parse_sitemap_url(sitemap_url) for sitemap_url in sitemap_urls], return_exceptions=True)
    
    for result in results:
        if isinstance(result, list):
            all_urls.extend(result)
    
    # Step 4: Deduplicate URLs
    return list(dict.fromkeys(all_urls))  # Preserves order while removing duplicates