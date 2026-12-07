import os
import subprocess
import tempfile

import requests
from parth_dl import InstagramDownloader

REEL_URL = "https://www.instagram.com/reel/De509VfoWhB/?cnvx=OWRhMGkxMzB0Nzhw"

info = InstagramDownloader(verbose=False, rate_limit=True, quiet=True).get_info(REEL_URL)
formats = []
for entry in info.get("entries", []):
    if entry.get("kind") == "video":
        formats.extend(
            item for item in entry.get("formats", [])
            if item.get("has_audio") is True and item.get("url")
        )

if not formats:
    raise SystemExit("FAIL: parth-dl returned no video format with audio")

selected = max(
    formats,
    key=lambda item: (
        (item.get("width") or 0) * (item.get("height") or 0),
        item.get("height") or 0,
    ),
)
media_url = selected["url"]
response = requests.get(
    media_url,
    headers={
        "User-Agent": "Mozilla/5.0",
        "Referer": "https://www.instagram.com/",
    },
    stream=True,
    timeout=90,
)
if response.status_code != 200:
    raise SystemExit(f"FAIL: CDN returned HTTP {response.status_code}")
if "video/mp4" not in (response.headers.get("Content-Type") or "").lower():
    raise SystemExit("FAIL: CDN response is not video/mp4")

with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as output:
    output_path = output.name
    for chunk in response.iter_content(chunk_size=1024 * 256):
        if chunk:
            output.write(chunk)

try:
    streams = subprocess.check_output(
        [
            "ffprobe", "-v", "error", "-show_entries", "stream=codec_type",
            "-of", "csv=p=0", output_path,
        ],
        text=True,
    ).splitlines()
    if "video" not in streams or "audio" not in streams:
        raise SystemExit(f"FAIL: expected video+audio streams, got {streams}")
    print(
        "PASS: parth-dl extracted a public Instagram Reel; "
        f"CDN HTTP {response.status_code}; "
        f"video+audio streams confirmed; bytes={os.path.getsize(output_path)}"
    )
finally:
    os.unlink(output_path)
