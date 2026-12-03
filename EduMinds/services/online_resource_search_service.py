"""
EduMinds AI â€“ Trusted Online Resource Discovery Service
Provides real-time online learning resource discovery from trusted educational
and documentation sources when local database resources are insufficient.
"""

import json
import re
import urllib.parse
import urllib.request
from typing import List, Dict, Any

# Authoritative Educational & Documentation Domains
TRUSTED_DOMAINS = [
    "docs.python.org", "python.org",
    "developer.mozilla.org", "mozilla.org",
    "react.dev", "reactjs.org",
    "docs.oracle.com", "oracle.com",
    "docs.djangoproject.com", "djangoproject.com",
    "flask.palletsprojects.com",
    "learn.microsoft.com", "microsoft.com",
    "geeksforgeeks.org",
    "w3schools.com",
    "freecodecamp.org",
    "khanacademy.org",
    "ocw.mit.edu", "mit.edu",
    "coursera.org",
    "edx.org",
    "en.wikipedia.org", "wikipedia.org",
    "leetcode.com",
    "stackoverflow.com",
    "baeldung.com",
    "tutorialspoint.com",
    "dev.to"
]

def _is_safe_url(url: str) -> bool:
    """Strictly validates URL scheme, format, and protocol safety."""
    if not url or not isinstance(url, str):
        return False
    url = url.strip()
    if url.startswith("javascript:") or url.startswith("data:"):
        return False
    try:
        parsed = urllib.parse.urlparse(url)
        if parsed.scheme not in ("http", "https"):
            return False
        if not parsed.netloc:
            return False
        return True
    except Exception:
        return False

def _extract_domain(url: str) -> str:
    """Extracts clean hostname for display and domain verification."""
    try:
        netloc = urllib.parse.urlparse(url).netloc.lower()
        return netloc.replace("www.", "")
    except Exception:
        return ""

def _is_trusted_domain(domain: str) -> bool:
    """Checks if hostname matches or belongs to trusted educational whitelist."""
    domain = domain.lower()
    for td in TRUSTED_DOMAINS:
        if domain == td or domain.endswith("." + td):
            return True
    return False

def search_trusted_online_resources(query: str, student_context: Dict[str, Any] = None, limit: int = 6, only_trusted: bool = True) -> List[Dict[str, str]]:
    """
    Queries real online educational resources using real-time search discovery.
    Returns safe, verified dict items containing title, description, url, source, and domain.
    Returns [] if no trusted results are found or if the network request fails.
    """
    if not query or not query.strip():
        return []

    clean_query = query.strip()
    
    search_keywords = clean_query

    # Target educational search string
    target_query = f"{search_keywords} tutorial documentation"
    encoded_query = urllib.parse.quote(target_query)

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    }

    discovered_results = []
    seen_urls = set()

    # Approach A: Query DuckDuckGo API (JSON response)
    try:
        api_url = f"https://api.duckduckgo.com/?q={encoded_query}&format=json&no_html=1&skip_disambig=1"
        req = urllib.request.Request(api_url, headers=headers)
        with urllib.request.urlopen(req, timeout=4.0) as resp:
            data = json.loads(resp.read().decode("utf-8"))

            # Process AbstractResult if available
            abstract_url = data.get("AbstractURL")
            abstract_text = data.get("AbstractText")
            heading = data.get("Heading")

            if _is_safe_url(abstract_url) and abstract_url not in seen_urls:
                domain = _extract_domain(abstract_url)
                discovered_results.append({
                    "title": heading or clean_query.title(),
                    "description": abstract_text[:200] if abstract_text else f"Official reference and tutorial for {clean_query}.",
                    "url": abstract_url,
                    "source": domain.title(),
                    "domain": domain,
                    "is_trusted": _is_trusted_domain(domain)
                })
                seen_urls.add(abstract_url)

            # Process RelatedTopics
            topics = data.get("RelatedTopics", [])
            for t in topics:
                if len(discovered_results) >= limit * 2:
                    break
                if isinstance(t, dict):
                    first_url = t.get("FirstURL")
                    text = t.get("Text", "")
                    if _is_safe_url(first_url) and first_url not in seen_urls:
                        domain = _extract_domain(first_url)
                        title = text.split(" - ")[0] if " - " in text else (text[:60] + "..." if len(text) > 60 else text)
                        discovered_results.append({
                            "title": title or clean_query.title(),
                            "description": text[:180] if text else f"Online learning guide for {clean_query}.",
                            "url": first_url,
                            "source": domain.title(),
                            "domain": domain,
                            "is_trusted": _is_trusted_domain(domain)
                        })
                        seen_urls.add(first_url)
    except Exception:
        pass

    # Approach B: DuckDuckGo Lite HTML Search fallback if JSON API returned insufficient results
    if len(discovered_results) < limit:
        try:
            html_url = f"https://html.duckduckgo.com/html/?q={encoded_query}"
            req = urllib.request.Request(html_url, headers=headers)
            with urllib.request.urlopen(req, timeout=5.0) as resp:
                raw_html = resp.read().decode("utf-8", errors="ignore")
                
                # Regex match for DuckDuckGo HTML result blocks
                matches = re.findall(r'<a class="result__url" href="([^"]+)">\s*([^<]+)\s*</a>.*?<a class="result__snippet[^"]*"[^>]*>(.*?)</a>', raw_html, re.DOTALL)
                
                for href, display_url, snippet in matches:
                    if len(discovered_results) >= limit * 2:
                        break

                    # Unquote DuckDuckGo redirect URL if needed
                    actual_url = href
                    if "uddg=" in href:
                        try:
                            actual_url = urllib.parse.unquote(href.split("uddg=")[1].split("&")[0])
                        except Exception:
                            actual_url = href

                    if _is_safe_url(actual_url) and actual_url not in seen_urls:
                        clean_snippet = re.sub(r'<[^>]+>', '', snippet).strip()
                        domain = _extract_domain(actual_url)
                        
                        # Extract title from nearby heading tag
                        title = display_url.strip()
                        
                        discovered_results.append({
                            "title": title or clean_query.title(),
                            "description": clean_snippet[:200] if clean_snippet else f"Educational resource covering {clean_query}.",
                            "url": actual_url,
                            "source": domain.title(),
                            "domain": domain,
                            "is_trusted": _is_trusted_domain(domain)
                        })
                        seen_urls.add(actual_url)
        except Exception:
            pass

    if only_trusted:
        discovered_results = [r for r in discovered_results if r.get("is_trusted")]

    # Prioritize trusted educational domains
    discovered_results.sort(key=lambda r: 0 if r.get("is_trusted") else 1)
    
    return discovered_results[:limit]

