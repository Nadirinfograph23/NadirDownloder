# ChatGPT change log — Nadir Downloader

## 2026-12-07 — Facebook audio and TikTok Photo Mode handling

Branch: `fix/facebook-audio-tiktok-photo-mode-2026-12-07`

### Changes prepared (not deployed)
- Route Facebook downloads through yt-dlp using the original Facebook post URL, instead of proxying a scraped CDN video-only URL. This allows yt-dlp to select a muxed stream or merge separate video/audio streams.
- Add FFmpeg to the Railway runtime image through Railpack's `deploy.aptPackages` configuration.
- Return HTTP 422 with a clear Arabic explanation when a TikTok Photo Mode URL resolves to a `/photo/` page unsupported by the video downloader, instead of returning a generic 502.
- TikTok video path remains on the existing yt-dlp flow.
- YouTube logic is not changed.

### Deployment requirements
- This branch has not been deployed to Railway.
- After merging, Railway should build with Railpack and include FFmpeg at runtime.
- Validate `ffmpeg -version` and `ffprobe -version` in the deployed container, then test Facebook video with audio and TikTok video.
- Test a TikTok Photo Mode URL and confirm it returns the explanatory 422 response.

### Rollback
- Revert the commits on this branch / PR to restore the prior CDN redirect path.
- Do not alter the YouTube downloader or its routing during rollback.
