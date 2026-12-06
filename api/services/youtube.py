"""
YouTube download service — uses ytdown.to API + process4.me.

Flow:
1. POST to https://app.ytdown.to/proxy.php with the YouTube URL
2. Get mediaItems list (Video MP4 entries per quality)
3. Poll each process4.me mediaUrl to get the final fileUrl
4. Return direct MP4 download links (no yt-dlp, no CDN expiry issues)

Retries: up to 3 attempts on the ytdown.to API.
Polling: up to 15 polls × 2s delay per quality (max ~30s per quality).
"""

import time
import requests as _requests
import yt_dlp

_UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/147.0.0.0 Safari/537.36'

_YTDOWN_URL = 'https://app.ytdown.to/proxy.php'
_YTDOWN_HEADERS = {
    'User-Agent': _UA,
    'Origin': 'https://app.ytdown.to',
    'Referer': 'https://app.ytdown.to/en27/',
    'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8',
    'X-Requested-With': 'XMLHttpRequest',
    'Accept': '*/*',
    'sec-ch-ua': '"Google Chrome";v="147", "Not.A/Brand";v="8", "Chromium";v="147"',
    'sec-ch-ua-mobile': '?0',
    'sec-ch-ua-platform': '"Windows"',
    'sec-fetch-dest': 'empty',
    'sec-fetch-mode': 'cors',
    'sec-fetch-site': 'same-origin',
}


_QUALITY_LABEL = {
    'FHD': '1080p',
    'HD':  '720p',
    'SD':  '480p',
}

_MAX_API_RETRIES = 3
_MAX_POLL_ATTEMPTS = 15
_POLL_DELAY = 2


def _resolve_ytdown_media(media_url, quality_label, media_format="mp4", media_type="video"):
    """Ask YTDown to resolve its media task; retain process4.me polling as fallback."""
    try:
        response = _requests.post(
            _YTDOWN_URL,
            data={'url': media_url},
            headers=_YTDOWN_HEADERS,
            timeout=25,
        )
        if response.status_code == 200:
            raw = response.text
            idx = raw.find('{')
            if idx >= 0:
                payload = response.json() if idx == 0 else __import__('json').loads(raw[idx:])
                api = payload.get('api', {})
                file_url = api.get('fileUrl') or payload.get('fileUrl')
                if file_url and str(file_url).startswith('https://'):
                    return {
                        'url': file_url,
                        'quality': quality_label,
                        'format': media_format,
                        'size': api.get('fileSize', ''),
                        'media_type': media_type,
                    }
    except Exception:
        pass
    # Some YTDown responses expose an asynchronous process4.me task URL instead.
    return _poll_process4me(media_url, quality_label, media_format, media_type)


def _poll_process4me(media_url, quality_label, media_format="mp4", media_type="video"):
    """Poll process4.me and return a resolved media link without exposing task URLs."""
    headers = {
        'User-Agent': _UA,
        'Referer': 'https://app.ytdown.to/',
        'Accept': 'application/json',
    }
    for _ in range(_MAX_POLL_ATTEMPTS):
        try:
            resp = _requests.get(media_url, headers=headers, timeout=15)
            if resp.status_code != 200:
                time.sleep(_POLL_DELAY)
                continue
            data = resp.json()
            status = data.get('status', '').lower()
            if status == 'completed':
                file_url = data.get('fileUrl', '')
                file_size = data.get('fileSize', '')
                if file_url:
                    return {
                        'url': file_url,
                        'quality': quality_label,
                        'format': media_format,
                        'size': file_size,
                        'media_type': media_type,
                    }
                return None
            if status in ('error', 'failed'):
                return None
            time.sleep(_POLL_DELAY)
        except Exception:
            time.sleep(_POLL_DELAY)
    return None


def _fetch_ytdown(url):
    """Resolve both video and audio using YTDown only; never invoke yt-dlp here."""
    last_error = "YTDown returned no usable media items"
    for attempt in range(1, _MAX_API_RETRIES + 1):
        try:
            resp = _requests.post(
                _YTDOWN_URL,
                data={'url': url},
                headers=_YTDOWN_HEADERS,
                timeout=30,
            )
            if resp.status_code != 200:
                last_error = f"YTDown HTTP {resp.status_code}"
                if attempt < _MAX_API_RETRIES:
                    time.sleep(1)
                    continue
                raise RuntimeError(last_error)

            raw = resp.text
            idx = raw.find('{')
            if idx < 0:
                raise RuntimeError("YTDown response contained no JSON")
            data = resp.json() if idx == 0 else __import__('json').loads(raw[idx:])
            api = data.get('api', {})
            status = (api.get('status') or '').lower()
            if status == 'error':
                code = api.get('code', '')
                last_error = f"YTDown API error {code}: {api.get('message') or 'unknown'}"
                if attempt < _MAX_API_RETRIES:
                    time.sleep(1)
                    continue
                raise RuntimeError(last_error)
            if api.get('service', '').upper() != 'YOUTUBE':
                raise RuntimeError("YTDown did not identify the URL as YouTube")
            if status != 'ok':
                last_error = f"YTDown unexpected API status: {status or 'empty'}"
                if attempt < _MAX_API_RETRIES:
                    time.sleep(1)
                    continue
                raise RuntimeError(last_error)

            title = api.get('title') or 'YouTube Video'
            thumbnail = api.get('imagePreviewUrl') or ''
            media_items = api.get('mediaItems', []) or []
            links = []
            seen = set()

            for item in media_items:
                kind = str(item.get('type') or '').lower()
                ext = str(item.get('mediaExtension') or '').lower().lstrip('.')
                media_url = item.get('mediaUrl') or ''
                if not media_url or kind not in ('video', 'audio'):
                    continue
                if kind == 'video' and ext not in ('mp4', 'm4v'):
                    continue
                if kind == 'audio' and ext not in ('m4a', 'mp3', 'aac', 'opus', 'webm'):
                    continue

                quality_raw = str(item.get('mediaQuality') or '')
                quality = _QUALITY_LABEL.get(quality_raw, quality_raw or ('Audio' if kind == 'audio' else 'Best Quality'))
                identity = (kind, ext, quality)
                if identity in seen:
                    continue
                seen.add(identity)

                task = str(item.get('mediaTask') or '').lower()
                if task == 'download':
                    resolved = {
                        'url': media_url,
                        'quality': quality,
                        'format': ext,
                        'size': item.get('mediaFileSize', ''),
                        'media_type': kind,
                    }
                else:
                    resolved = _resolve_ytdown_media(media_url, quality, ext, kind)
                if resolved:
                    links.append(resolved)

            if not links:
                types = sorted({str(x.get('type')) + '/' + str(x.get('mediaExtension')) for x in media_items})
                last_error = "YTDown supplied no resolved video/audio links; media types=" + ",".join(types[:12])
                raise RuntimeError(last_error)

            if not any(x.get('media_type') == 'video' for x in links):
                last_error = "YTDown audio resolved but no MP4 video link resolved"
            if not any(x.get('media_type') == 'audio' for x in links):
                last_error = "YTDown video resolved but no separate audio link resolved"

            return title, thumbnail, links, last_error if len(links) else None

        except RuntimeError:
            if attempt >= _MAX_API_RETRIES:
                raise
            time.sleep(1)
        except Exception as exc:
            last_error = f"YTDown request failed: {type(exc).__name__}: {str(exc)[:240]}"
            if attempt < _MAX_API_RETRIES:
                time.sleep(1)
                continue
            raise RuntimeError(last_error)

    raise RuntimeError(last_error)


_YTDLP_RETRY_SETS = [
    {
        'extractor_args': {
            'youtube': {
                'player_client': ['tv_embedded'],
                'player_skip': ['configs', 'webpage'],
            }
        },
    },
    {
        'http_headers': {
            'User-Agent': (
                'Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) '
                'AppleWebKit/605.1.15 (KHTML, like Gecko) '
                'Version/17.0 Mobile/15E148 Safari/604.1'
            )
        },
        'extractor_args': {
            'youtube': {
                'player_client': ['ios', 'android_vr'],
                'player_skip': ['configs'],
            }
        },
    },
    {'extractor_args': {'youtube': {'player_client': ['android_vr', 'web_safari']}}},
    {},
]


def _fetch_ytdlp(url, cookie_file=None):
    """Fallback extractor; returns both progressive MP4 video and audio-only formats."""
    base_opts = {
        'quiet': True,
        'no_warnings': True,
        'skip_download': True,
        'noplaylist': True,
        'socket_timeout': 25,
        'extractor_retries': 2,
        'age_limit': 99,
    }
    if cookie_file:
        base_opts['cookiefile'] = cookie_file

    last_exc = None
    for retry_set in _YTDLP_RETRY_SETS:
        try:
            opts = {**base_opts, **retry_set}
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=False)
            if not info:
                continue

            formats = info.get('formats') or []
            links = []
            progressive = [
                f for f in formats
                if f.get('url') and f.get('vcodec') != 'none'
                and f.get('acodec') != 'none' and f.get('ext') == 'mp4'
            ]
            progressive.sort(key=lambda f: f.get('height') or 0, reverse=True)
            seen_video = set()
            for f in progressive:
                height = f.get('height')
                quality = f'{height}p' if height else 'Best Quality'
                if quality in seen_video:
                    continue
                seen_video.add(quality)
                links.append({
                    'url': f['url'],
                    'quality': quality,
                    'format': 'mp4',
                    'size': _format_bytes(f.get('filesize') or f.get('filesize_approx')),
                    'media_type': 'video',
                })
                if len(seen_video) >= 4:
                    break

            audio_only = [
                f for f in formats
                if f.get('url') and f.get('acodec') != 'none'
                and f.get('vcodec') == 'none' and f.get('ext') in ('m4a', 'mp3', 'opus', 'webm')
            ]
            audio_only.sort(key=lambda f: (f.get('abr') or 0), reverse=True)
            if audio_only:
                f = audio_only[0]
                links.append({
                    'url': f['url'],
                    'quality': f'{int(f.get("abr") or 0)}kbps' if f.get('abr') else 'Audio',
                    'format': f.get('ext') or 'm4a',
                    'size': _format_bytes(f.get('filesize') or f.get('filesize_approx')),
                    'media_type': 'audio',
                })

            if not links and info.get('url'):
                height = info.get('height')
                links.append({
                    'url': info['url'],
                    'quality': f'{height}p' if height else 'Best Quality',
                    'format': 'mp4',
                    'size': '',
                    'media_type': 'video',
                })

            if links:
                return info.get('title') or 'YouTube Video', info.get('thumbnail') or '', links
        except Exception as e:
            last_exc = e
            continue

    if last_exc:
        raise RuntimeError(str(last_exc))
    raise RuntimeError('yt-dlp could not extract any formats')


def _format_bytes(num_bytes):
    if not num_bytes:
        return ''
    mb = num_bytes / (1024 * 1024)
    return f"{mb:.1f} MB" if mb >= 1 else f"{num_bytes / 1024:.0f} KB"


def extract_youtube(url, cookie_file=None):
    """Try YTDown first, report its exact outcome, then use yt-dlp as fallback."""
    ytdown_diagnostic = None
    try:
        title, thumbnail, links, diagnostic = _fetch_ytdown(url)
        result = {
            'success': True,
            'title': title,
            'thumbnail': thumbnail,
            'platform': 'youtube',
            'provider': 'ytdown',
            'links': links,
        }
        if diagnostic:
            result['ytdown_note'] = diagnostic
        return result
    except Exception as exc:
        ytdown_diagnostic = str(exc)[:400]

    try:
        title, thumbnail, links = _fetch_ytdlp(url, cookie_file)
        return {
            'success': True,
            'title': title,
            'thumbnail': thumbnail,
            'platform': 'youtube',
            'provider': 'yt-dlp-fallback',
            'ytdown_error': ytdown_diagnostic,
            'links': links,
        }
    except Exception as exc:
        msg = str(exc).lower()
        if 'unavailable' in msg or 'private' in msg:
            return {
                'success': False,
                'provider': 'none',
                'ytdown_error': ytdown_diagnostic,
                'error': 'This video is private or unavailable.',
            }
        return {
            'success': False,
            'provider': 'none',
            'ytdown_error': ytdown_diagnostic,
            'error': f'Could not extract YouTube video. {exc}',
        }
