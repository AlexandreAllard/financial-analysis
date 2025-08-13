from typing import TypedDict, List
from datetime import datetime, timezone, timedelta
import os
import requests
import xml.etree.ElementTree as ET
import re
from urllib.parse import urljoin, urlparse

class Article(TypedDict, total=False):
    title: str
    url: str
    source: str
    published: str
    content: str  # Add content field


def _format_date(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%d")


def _extract_article_content(url: str, max_length: int = 1000) -> str:
    """
    Attempt to extract readable content from article URL.
    Returns first max_length characters of clean text.
    """
    try:
        # Skip problematic URLs
        if not url or not url.startswith(('http://', 'https://')):
            return ""
        
        # Add user agent to avoid blocking
        headers = {
            'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            'Accept-Language': 'en-US,en;q=0.5',
            'Accept-Encoding': 'gzip, deflate',
            'Connection': 'keep-alive',
        }
        
        response = requests.get(url, headers=headers, timeout=10, allow_redirects=True)
        response.raise_for_status()
        
        # Basic content extraction - find text in common article tags
        html = response.text
        
        # Remove script and style elements
        html = re.sub(r'<script[^>]*>.*?</script>', '', html, flags=re.DOTALL | re.IGNORECASE)
        html = re.sub(r'<style[^>]*>.*?</style>', '', html, flags=re.DOTALL | re.IGNORECASE)
        
        # Try to find article content in common patterns
        patterns = [
            r'<article[^>]*>(.*?)</article>',
            r'<div[^>]*class="[^"]*article[^"]*"[^>]*>(.*?)</div>',
            r'<div[^>]*class="[^"]*content[^"]*"[^>]*>(.*?)</div>',
            r'<div[^>]*class="[^"]*story[^"]*"[^>]*>(.*?)</div>',
            r'<div[^>]*class="[^"]*body[^"]*"[^>]*>(.*?)</div>',
            r'<div[^>]*id="[^"]*article[^"]*"[^>]*>(.*?)</div>',
            r'<div[^>]*id="[^"]*content[^"]*"[^>]*>(.*?)</div>',
            r'<main[^>]*>(.*?)</main>',
            r'<section[^>]*class="[^"]*article[^"]*"[^>]*>(.*?)</section>',
        ]
        
        content = ""
        for pattern in patterns:
            matches = re.search(pattern, html, re.DOTALL | re.IGNORECASE)
            if matches:
                content = matches.group(1)
                break
        
        if not content:
            # Fallback: extract text from body
            body_match = re.search(r'<body[^>]*>(.*?)</body>', html, re.DOTALL | re.IGNORECASE)
            if body_match:
                content = body_match.group(1)
        
        # Clean HTML tags and normalize whitespace
        content = re.sub(r'<[^>]+>', ' ', content)
        content = re.sub(r'\s+', ' ', content)
        content = content.strip()
        
        # Return first max_length characters
        if len(content) > max_length:
            content = content[:max_length] + "..."
        
        return content
        
    except Exception:
        return ""


def _provider_marketaux(symbol: str, ts_unix: int, limit: int = 10) -> List[Article]:
    api_key = os.getenv("MARKETAUX_API_KEY")
    if not api_key:
        return []
    base_url = "https://api.marketaux.com/v1/news/all"
    ts = datetime.fromtimestamp(ts_unix, tz=timezone.utc)
    start = _format_date(ts - timedelta(days=7))
    end = _format_date(ts + timedelta(days=7))
    params = {
        "symbols": symbol,
        "filter_entities": "true",
        "language": "en",
        "published_after": start,
        "published_before": end,
        "limit": str(limit),
        "api_token": api_key,
    }
    try:
        r = requests.get(base_url, params=params, timeout=6)
        r.raise_for_status()
        data = r.json()
        items = data.get("data") or []
        articles: List[Article] = []
        for it in items:
            title = it.get("title")
            url = it.get("url") or it.get("link")
            if not title or not url:
                continue
            src = (it.get("source") or {}).get("name") if isinstance(it.get("source"), dict) else (it.get("source") or "")
            published = it.get("published_at") or it.get("published") or ""
            
            # Extract article content for better analysis
            content = _extract_article_content(url, max_length=800)
            
            articles.append({
                "title": str(title),
                "url": str(url),
                "source": str(src) if src else "",
                "published": str(published) if published else "",
                "content": content,
            })
        return articles
    except Exception:
        return []


def _provider_google_rss(symbol: str, ts_unix: int, limit: int = 10) -> List[Article]:
    # Check if the requested date is recent (within last 30 days) or historical
    ts = datetime.fromtimestamp(ts_unix, tz=timezone.utc)
    now = datetime.now(tz=timezone.utc)
    days_ago = (now - ts).days
    
    # For historical dates (older than 30 days), return informative message
    if days_ago > 30:
        target_date = ts.strftime("%B %d, %Y")
        return [{
            "title": f"⚠️ Historical News Not Available - No articles found for {symbol} around {target_date}",
            "url": f"https://finance.yahoo.com/quote/{symbol}/news/",
            "source": "System Message",
            "published": f"Requested date: {target_date} ({days_ago} days ago)",
        }, {
            "title": f"💡 Tip: Configure MARKETAUX_API_KEY for historical news access",
            "url": "https://www.marketaux.com/",
            "source": "Configuration Help",
            "published": "MarketAux provides historical financial news data",
        }]
    
    # For recent dates, fetch from Google News
    q = f"{symbol} stock"
    url = "https://news.google.com/rss/search"
    
    # Use a more specific date range for better results
    days_range = min(14, max(7, days_ago + 3))  # Adjust range based on how recent the date is
    params = {
        "q": f"{q} when:{days_range}d",
        "hl": "en-US",
        "gl": "US",
        "ceid": "US:en",
    }
    try:
        r = requests.get(url, params=params, timeout=6)
        r.raise_for_status()
        rss = r.text
        root = ET.fromstring(rss)
        
        # Google RSS uses 'item' under channel
        items = root.findall(".//item")
        articles: List[Article] = []
        
        # Add date context header
        target_date = ts.strftime("%B %d, %Y")
        articles.append({
            "title": f"📅 Showing recent news for {symbol} (requested: {target_date})",
            "url": f"https://finance.yahoo.com/quote/{symbol}/news/",
            "source": "Date Context",
            "published": f"Note: Google News only provides recent articles, not historical ones for {target_date}",
        })
        
        for it in items[:limit-1]:  # -1 to account for the header
            title_el = it.find("title")
            link_el = it.find("link")
            pub_el = it.find("pubDate")
            title = title_el.text if title_el is not None else None
            link = link_el.text if link_el is not None else None
            published = pub_el.text if pub_el is not None else None
            if not title or not link:
                continue
            
            # Attempt to extract source from title suffix (" - Source")
            source = ""
            if " - " in title:
                parts = title.rsplit(" - ", 1)
                if len(parts) == 2:
                    source = parts[1]
                    title = parts[0]
            
            # Extract content for better analysis
            content = _extract_article_content(link, max_length=600)
            
            # Mark as recent news with clear distinction
            articles.append({
                "title": f"[RECENT] {title}",
                "url": link,
                "source": source,
                "published": published or "",
                "content": content,
            })
        return articles
    except Exception:
        target_date = ts.strftime("%B %d, %Y")
        return [{
            "title": f"❌ Unable to fetch news for {symbol} around {target_date}",
            "url": f"https://finance.yahoo.com/quote/{symbol}/news/",
            "source": "Error",
            "published": "Please check your internet connection or try again later",
        }]


def aggregate_context(symbol: str, ts_unix: int) -> List[Article]:
    # Try MarketAux first if configured
    arts = _provider_marketaux(symbol, ts_unix)
    if arts:
        return arts
    # TODO: Add other providers using FINANCIAL_NEWS_API_KEY here when available
    # Fallback to Google News RSS (with improved date handling)
    return _provider_google_rss(symbol, ts_unix) 