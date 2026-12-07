"""
Instagram download service.

Strategy:
1. InDown public form fallback (no cookies/login)
2. snapinsta.app scraper — returns actual CDN URLs (no login needed)
3. instasave.io API fallback
4. yt-dlp anonymously (works for some public posts)
5. Instagram embed page scraping

The returned link URL is a direct CDN URL so the proxy can stream it
without re-running yt-dlp (which requires login and is blocked by Instagram).
"""

import re
import time
import json
import requests as _requests
import yt_dlp

_UA_DESKTOP = (
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
    'AppleWebKit/537.36 (KHTML, like Gecko) '
    'Chrome/124.0.0.0 Safari/537.36'
)
_UA_MOBILE = (
    'Mozilla/5.0 (Linux; Android 13; SM-G991B) '
    'AppleWebKit/537.36 (KHTML, like Gecko) '
    'Chrome/124.0.0.0 Mobile Safari/537.36'
)

_FORMAT = 'best[ext=mp4]/bestvideo[ext=mp4]+bestaudio[ext=m4a]/best'
_MAX_RETRIES = 2

_CDN_RE = re.compile(
    r'https://[^\s"\'<>]+(?:cdninstagram\.com|fbcdn\.net)[^\s"\'<>]*\.mp4[^\s"\'<>]*'
)


def _get_shortcode(url):
    m = re.search(r'/(?:p|reel|tv|videos)/([A-Za-z0-9_-]+)', url)
    return m.group(1) if m else None


# ── Strategy 2: snapinsta.app ────────────────────────────────────────────────

def _try_snapinsta(url):
    """
    Scrape snapinsta.app to get direct CDN video URLs.
    Returns a list of {'url': cdn_url, 'quality': ..., 'format': 'mp4', 'size': ''}
    """
    try:
        session = _requests.Session()
        session.headers.update({
            'User-Agent': _UA_DESKTOP,
            'Accept-Language': 'en-US,en;q=0.9',
        })

        # Get CSRF token
        home = session.get('https://snapinsta.app/', timeout=15)
        if home.status_code != 200:
            return []

        token_m = re.search(r'name="_token"\s+value="([^"]+)"', home.text)
        if not token_m:
            token_m = re.search(r'"_token"\s*:\s*"([^"]+)"', home.text)
        token = token_m.group(1) if token_m else ''

        resp = session.post(
            'https://snapinsta.app/action.php',
            data={'url': url, 'lang': 'en', 'q': url, 'token': token},
            headers={
                'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8',
                'X-Requested-With': 'XMLHttpRequest',
                'Referer': 'https://snapinsta.app/',
                'Origin': 'https://snapinsta.app',
            },
            timeout=20,
        )

        if resp.status_code != 200:
            return []

        ct = resp.headers.get('Content-Type', '')
        if 'json' in ct:
            try:
                data = resp.json()
                html_content = data.get('data', '') or ''
            except Exception:
                html_content = resp.text
        else:
            html_content = resp.text

        # Unescape HTML entities and unicode escapes
        html_content = (html_content
                        .replace('\\u0026', '&')
                        .replace('\\/', '/')
                        .replace('&amp;', '&')
                        .replace('%2F', '/'))

        cdn_urls = _CDN_RE.findall(html_content)

        # Also look for href attributes containing CDN URLs
        href_matches = re.findall(
            r'href=["\']([^"\']*(?:cdninstagram\.com|fbcdn\.net)[^"\']*\.mp4[^"\']*)["\']',
            html_content,
        )
        cdn_urls.extend(href_matches)

        seen = set()
        links = []
        for u in cdn_urls:
            u = u.strip().rstrip('\\').rstrip('"').rstrip("'")
            if u in seen or not u.startswith('http'):
                continue
            seen.add(u)
            links.append({
                'url': u,
                'quality': 'Best Quality',
                'format': 'mp4',
                'size': '',
            })

        return links[:3]

    except Exception:
        return []


# ── Strategy 3: instasave.io ─────────────────────────────────────────────────

def _try_instasave(url):
    """
    Try instasave.io as a fallback scraper.
    Returns a list of CDN link dicts.
    """
    try:
        session = _requests.Session()
        session.headers.update({'User-Agent': _UA_DESKTOP})

        home = session.get('https://instasave.io/', timeout=15)
        if home.status_code != 200:
            return []

        token_m = re.search(r'name="_token"\s+value="([^"]+)"', home.text)
        token = token_m.group(1) if token_m else ''

        resp = session.post(
            'https://instasave.io/download',
            data={'url': url, '_token': token},
            headers={
                'Content-Type': 'application/x-www-form-urlencoded',
                'Referer': 'https://instasave.io/',
                'Origin': 'https://instasave.io',
            },
            timeout=20,
        )

        if resp.status_code != 200:
            return []

        html_content = resp.text.replace('\\/', '/').replace('&amp;', '&')
        cdn_urls = _CDN_RE.findall(html_content)

        seen = set()
        links = []
        for u in cdn_urls:
            u = u.strip()
            if u in seen or not u.startswith('http'):
                continue
            seen.add(u)
            links.append({'url': u, 'quality': 'Best Quality', 'format': 'mp4', 'size': ''})

        return links[:3]

    except Exception:
        return []


# ── Strategy 4: yt-dlp ───────────────────────────────────────────────────────

def _try_ytdlp(url):
    """
    Try yt-dlp extraction. Returns (title, thumbnail, cdn_url) on success, or None.
    """
    base_opts = {
        'quiet': True,
        'no_warnings': True,
        'skip_download': True,
        'noplaylist': True,
        'socket_timeout': 30,
        'extractor_retries': 2,
        'format': _FORMAT,
    }
    for ua in [_UA_MOBILE, _UA_DESKTOP]:
        try:
            opts = {**base_opts, 'http_headers': {'User-Agent': ua}}
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=False)
                if not info:
                    continue
                title = info.get('title', '') or ''
                thumbnail = info.get('thumbnail', '') or ''

                # Try to get a direct CDN URL
                cdn_url = None
                for f in (info.get('formats') or []):
                    fu = f.get('url', '')
                    if fu and ('cdninstagram' in fu or 'fbcdn' in fu) and fu.startswith('http'):
                        cdn_url = fu
                        break
                if not cdn_url:
                    fu = info.get('url', '')
                    if fu and ('cdninstagram' in fu or 'fbcdn' in fu):
                        cdn_url = fu

                if cdn_url:
                    return title, thumbnail, cdn_url
                elif title:
                    return title, thumbnail, None
        except Exception:
            pass

    return None


# ── Strategy 5: embed page ───────────────────────────────────────────────────

def _try_embed_page(url):
    """
    Scrape the Instagram embed page for CDN video URLs.
    Returns list of link dicts or empty list.
    """
    shortcode = _get_shortcode(url)
    if not shortcode:
        return []

    embed_urls = [
        f'https://www.instagram.com/p/{shortcode}/embed/captioned/',
        f'https://www.instagram.com/p/{shortcode}/embed/',
        f'https://www.instagram.com/reel/{shortcode}/embed/',
    ]

    patterns = [
        r'data-video-url="([^"]+)"',
        r'"videoUrl"\s*:\s*"([^"]+)"',
        r'"video_url"\s*:\s*"([^"]+)"',
        r'<video[^>]+src="([^"]+)"',
    ]

    for embed_url in embed_urls:
        for ua in (_UA_MOBILE, _UA_DESKTOP):
            try:
                headers = {
                    'User-Agent': ua,
                    'Accept': 'text/html,application/xhtml+xml,*/*;q=0.8',
                    'Accept-Language': 'en-US,en;q=0.9',
                    'Referer': 'https://www.instagram.com/',
                }
                resp = _requests.get(embed_url, headers=headers, timeout=15)
                if resp.status_code not in (200, 304):
                    continue
                html = resp.text

                links = []
                seen = set()
                for pat in patterns:
                    for vu in re.findall(pat, html):
                        vu = (vu.replace('\\/', '/')
                                .replace('&amp;', '&')
                                .replace('\\u0026', '&'))
                        if vu.startswith('http') and ('cdninstagram' in vu or 'fbcdn' in vu):
                            if vu not in seen:
                                seen.add(vu)
                                links.append({
                                    'url': vu,
                                    'quality': 'Best Quality',
                                    'format': 'mp4',
                                    'size': '',
                                })

                if links:
                    return links[:2]

            except Exception:
                continue

    return []



# ── Public InDown fallback (no cookies/login) ────────────────────────────────
def _try_indown(url):
    """Discover InDown's public form dynamically; never use private/session endpoints."""
    try:
        from bs4 import BeautifulSoup
        session = _requests.Session()
        session.headers.update({'User-Agent': _UA_DESKTOP})
        page = session.get('https://indown.io/fr4', timeout=20)
        if page.status_code != 200:
            return []
        soup = BeautifulSoup(page.text, 'html.parser')
        for form in soup.find_all('form'):
            action = _requests.compat.urljoin(page.url, form.get('action') or page.url)
            if (_requests.compat.urlparse(action).hostname or '').lower() not in ('indown.io', 'www.indown.io'):
                continue
            data, candidates = {}, []
            for field in form.find_all(['input', 'textarea', 'button', 'select']):
                name = field.get('name')
                if not name:
                    continue
                typ = (field.get('type') or '').lower()
                if field.name == 'button':
                    # Named submit buttons are part of normal HTML form submission.
                    if typ in ('', 'submit', 'button'):
                        data[name] = field.get('value', field.get_text(strip=True))
                    continue
                if field.name == 'select':
                    selected = field.find('option', selected=True) or field.find('option')
                    if selected is not None:
                        data[name] = selected.get('value', selected.get_text(strip=True))
                    continue
                if typ == 'hidden':
                    data[name] = field.get('value', '')
                elif typ in ('submit', 'button'):
                    # Include named submit controls; some public forms require them.
                    data[name] = field.get('value', '')
                elif typ not in ('checkbox', 'radio', 'file'):
                    candidates.append((name, field))
            target = next((x for x in candidates if any(
                word in (x[0] + ' ' + x[1].get('id', '') + ' ' +
                         x[1].get('placeholder', '')).lower()
                for word in ('url', 'link'))), None)
            if target is None and len(candidates) == 1:
                target = candidates[0]
            if target is None:
                continue
            data[target[0]] = url
            headers = {'Referer': page.url, 'Origin': 'https://indown.io'}
            method = (form.get('method') or 'get').strip().lower()
            if method == 'get':
                response = session.get(action, params=data, headers=headers, timeout=25)
            else:
                response = session.post(action, data=data, headers=headers, timeout=25)
            if response.status_code != 200:
                continue
            html = response.text.replace('\\/', '/').replace('&amp;', '&').replace('\\u0026', '&')
            matches = _CDN_RE.findall(html)
            matches += re.findall(r"https?://[^\s\"'<>]+\.mp4(?:\?[^\s\"'<>]*)?", html, re.I)
            result, seen = [], set()
            for item in matches:
                if item not in seen and any(host in item.lower() for host in ('cdninstagram', 'fbcdn')):
                    seen.add(item)
                    result.append({'url': item, 'quality': 'Best Quality', 'format': 'mp4', 'size': ''})
            if result:
                return result[:3]
    except Exception:
        return []
    return []


# ── Open-source parth-dl fallback (no cookies/login/API key) ───────────────────
def _try_parth_dl(url):
    """
    Use parth-dl as an independent extractor for public Instagram media.
    Return only short-lived Instagram CDN URLs that include audio.
    """
    try:
        from parth_dl import InstagramDownloader

        downloader = InstagramDownloader(
            verbose=False,
            rate_limit=True,
            quiet=True,
            overwrite=False,
        )
        info = downloader.get_info(url) or {}
        links = []
        for entry in (info.get('entries') or []):
            if entry.get('kind') != 'video':
                continue
            formats = [
                item for item in (entry.get('formats') or [])
                if item.get('has_audio') is True and item.get('url')
            ]
            # Prefer the largest available rendition that already contains audio.
            if not formats:
                continue
            selected = max(
                formats,
                key=lambda item: (
                    (item.get('width') or 0) * (item.get('height') or 0),
                    item.get('height') or 0,
                ),
            )
            media_url = selected.get('url', '')
            parsed = _requests.compat.urlparse(media_url)
            host = (parsed.hostname or '').lower()
            if parsed.scheme != 'https' or not (
                host.endswith('cdninstagram.com') or host.endswith('fbcdn.net')
            ):
                continue
            height = selected.get('height')
            links.append({
                'url': media_url,
                'quality': f'{height}p' if height else 'Best Quality',
                'format': 'mp4',
                'size': '',
            })
        if links:
            return links[:3], info.get('title', ''), info.get('thumbnail', '') or ''
    except Exception:
        # Keep the rest of the existing fallback chain available on any failure.
        pass
    return [], '', ''


# ── Main extractor ────────────────────────────────────────────────────────────

def extract_instagram(url):
    """
    Extract Instagram video. Tries multiple strategies to get direct CDN URLs
    so the proxy can stream without re-running yt-dlp.
    """

    def _success(links, title='', thumbnail=''):
        return {
            'success': True,
            'title': title or 'Instagram Video',
            'thumbnail': thumbnail or '',
            'platform': 'instagram',
            'links': links,
        }

    # Strategy 1: InDown public form (no cookies)
    links = _try_indown(url)
    if links:
        return _success(links)

    # Strategy 2: parth-dl open-source fallback (public media, no cookies)
    links, title, thumbnail = _try_parth_dl(url)
    if links:
        return _success(links, title, thumbnail)

    # Strategy 3: snapinsta (most reliable for public posts)
    links = _try_snapinsta(url)
    if links:
        return _success(links)

    # Strategy 4: instasave.io fallback
    links = _try_instasave(url)
    if links:
        return _success(links)

    # Strategy 5: yt-dlp (direct CDN URL extraction)
    result = _try_ytdlp(url)
    if result is not None:
        title, thumbnail, cdn_url = result
        if cdn_url:
            return _success(
                [{'url': cdn_url, 'quality': 'Best Quality', 'format': 'mp4', 'size': ''}],
                title, thumbnail,
            )

    # Strategy 6: embed page scraping
    links = _try_embed_page(url)
    if links:
        return _success(links)

    return {
        'success': False,
        'error': (
            'Could not extract this Instagram video. '
            'Only public posts are supported. Private or login-gated posts cannot be downloaded.'
        ),
    }
