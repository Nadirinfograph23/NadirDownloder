"""
YouTube download service — yt-dlp only.
YTDown has been intentionally removed after repeated HTTP 403 responses.
Returns progressive MP4 video links and a separate audio-only link when
available. Link extraction is not represented as a completed file download.
"""

import yt_dlp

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
    """Extract YouTube video and audio links using yt-dlp only."""
    try:
        title, thumbnail, links = _fetch_ytdlp(url, cookie_file)
        has_video = any(x.get("media_type") == "video" for x in links)
        has_audio = any(x.get("media_type") == "audio" for x in links)
        return {
            "success": bool(has_video or has_audio),
            "title": title,
            "thumbnail": thumbnail,
            "platform": "youtube",
            "provider": "yt-dlp",
            "links": links,
            "video_available": has_video,
            "audio_available": has_audio,
        }
    except Exception as exc:
        msg = str(exc).lower()
        if "unavailable" in msg or "private" in msg:
            return {"success": False, "provider": "none",
                    "error": "This video is private or unavailable."}
        return {"success": False, "provider": "none",
                "error": f"Could not extract YouTube video. {exc}"}
