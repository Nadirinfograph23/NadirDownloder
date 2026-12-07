# Instagram downloader — public/no-cookie mode

Date: 2026-12-07

## Scope
- Instagram downloads in Nadir Downloader must use public, no-login extraction only.
- Do not request, store, configure, or transmit the user's Instagram session cookies.
- Private/login-gated posts are unsupported and should return a clear error.
- This change is isolated to Instagram extraction paths.

## Changes on branch
Branch: `fix/instagram-public-no-cookies-2026-12-07`

- `api/download.py`: Instagram service is called without a cookie argument; the Instagram extractor has no cookie-file support; Facebook, TikTok, YouTube, Pinterest, and X routing is unchanged.
- `script.js` and `index.html`: Instagram is now detected and shown as a supported platform, and the existing `/api/download` route is used.
- `api/services/instagram.py`: removed the optional Instagram cookie-file fallback; Snapinsta, Instasave, anonymous yt-dlp, and embed scraping remain.
- `api/ig_download.py`: removed `IG_SESSION_ID` cookie construction from the legacy endpoint; yt-dlp fallback is anonymous.
- No UVD files, DZ Agent integration, frontend UI, or Vercel settings are changed.

## Verification still required
- Run Python syntax/import checks and inspect deployment logs.
- Test a public Instagram Reel and a public Instagram post.
- Confirm the resulting MP4 contains audio and can be downloaded.
- Confirm private/login-gated posts fail safely without asking for cookies.
- Confirm other platform download paths remain unchanged.

## Deployment and rollback
- This is a feature branch only; it is not merged into `main` and has not been deployed.
- To roll back, restore the three modified Python files from `main`, or close/delete this feature branch.
- Do not deploy to production or merge to `main` without explicit user approval.


## Third-party public downloader fallbacks (2026-12-07)
- Added an isolated InDown public-form attempt before existing Instagram extractors. The helper now respects the form's declared GET/POST method and validates the action hostname.
- Added an isolated PinDown public-form attempt using the user's supplied `https://pindown.io/fr2` page, after yt-dlp and before direct-page scraping in Pinterest extraction. The helper now respects the form's declared GET/POST method and validates the action hostname.
- Both helpers discover the public HTML form and its field names at runtime rather than hardcoding undocumented field names; they preserve hidden fields and named submit controls, and follow the form's declared GET/POST method.
- Only direct CDN MP4 URLs are accepted (Instagram CDN hosts; Pinterest pinimg.com).
- Pinterest link validation now retains candidate links if all HEAD checks are inconclusive, matching the main API's conservative behavior because some CDNs do not support HEAD even when video GET requests work.
- Corrected the Instagram strategy labels and Pinterest extractor strategy description.
- No cookies, login, private-download endpoint, or authenticated content is used.
- Existing extractors remain as fallbacks. Facebook, TikTok, YouTube, and X routing was not intentionally changed.
- The live PinDown page exposes a public Pinterest URL input and download action, but the actual form submission protocol and returned media were not verified here. InDown could not be inspected through the available page reader.
- GitHub push workflow runs were not found for the latest commits. Python syntax checks and real public-post download tests remain outstanding. These additions are not yet confirmed working.


## Automated syntax validation (2026-12-07)
- Added `.github/workflows/python-syntax.yml` on this feature branch.
- GitHub Actions now compiles `api/` and `server.py` with Python 3.12 on pushes and pull requests to this branch.
- Workflow commit: `f0c206849cc5e6d71fd134e3740e922b385bc10d`.
- GitHub Actions run #1 completed successfully: Python 3.12 compiled all files under `api/` and `server.py` without syntax errors. [Run details](https://github.com/Nadirinfograph23/NadirDownloder/actions/runs/47887543389).


## Form parser regression tests (2026-12-07)
- Both public-form parsers now preserve named HTML submit buttons and selected `select` values in addition to input/textarea fields.
- Added offline unit tests covering successful mocked InDown and PinDown form parsing, including hidden fields and named submit controls.
- Added tests proving both parsers reject forms whose action points outside the respective downloader domain.
- GitHub Actions run #7 passed: dependency installation, all public-form parser unit tests, and Python compile checks completed successfully. [Run details](https://github.com/Nadirinfograph23/NadirDownloder/actions/runs/47888436510).
- These are mocked parser tests only. They do not submit a real Instagram/Pinterest URL to InDown/PinDown and do not prove live media extraction or audio playback.
- No production deployment, merge to `main`, or cookie/login access was performed.


## Pull request validation readiness (2026-12-07)
- Corrected the GitHub Actions pull-request trigger so validation runs when this feature branch is proposed for merge into `main`; push validation remains scoped to this feature branch.
- The passing unit tests are mocked form-parser regression tests, not end-to-end downloads. A real public Instagram Reel and a real public Pinterest video Pin still need successful extraction and audio/playback verification before merging.
- The branch has not been merged or deployed. Do not treat a green parser-test workflow as proof that the external downloader sites currently return working media URLs.


## Supplied Pinterest link test attempt (2026-12-07)
- User supplied public short link: `https://pin.it/6vjufgYfL`.
- Attempted a temporary GitHub Actions live extraction and media-response check. The workflow-run API did not report a run for the test commits, so no live extraction result could be observed.
- The short-link page was also inaccessible to the available web inspection tool. This is not evidence that the Pin itself is unavailable.
- Removed the temporary live-test workflow and restored the routine CI workflow; no persistent live test tied to this user's URL remains.
- The supplied Pin is still unverified end-to-end. Do not merge until the extractor returns a working media URL and its response is confirmed as video/binary media.
