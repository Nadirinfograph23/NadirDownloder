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


## 2026-12-07 — تشخيص دمج صوت Facebook

- إضافة حقول تشخيص غير مؤثرة في التنزيل إلى `/api/status`: `ffmpeg_available` و`ffmpeg_version` و`ffprobe_available`.
- الهدف: التحقق من وجود FFmpeg فعليًا داخل صورة Railway قبل اعتبار دمج صوت/فيديو Facebook جاهزًا.
- مسار Facebook في `yt-dlp` يطلب أفضل فيديو + أفضل صوت، مع `merge_output_format=mp4`; يلزم اختبار فعلي لملف Facebook للتأكد من وجود مسار صوت داخل الناتج.
- لم يتم نشر الفرع أو تغيير الخدمة الحية. الخدمة الحالية على Railway لا تزال تعرض آخر نشر من فرع اختبار YouTube، وليس فرع إصلاح Facebook هذا.


## 2026-12-07 — تفعيل إعادة استخراج Instagram وPinterest عبر yt-dlp

- إضافة `instagram` و`pinterest` إلى `YTDLP_PLATFORMS` حتى لا يحاول proxy تنزيل CDN قديم أو رابط مباشر منتهي الصلاحية؛ يعاد استخراج الرابط الأصلي عند بدء التنزيل.
- إعدادات Instagram وPinterest الموجودة في `_ydl_opts_for_platform` تُستخدم كما هي، مع FFmpeg ودمج MP4 المتاحين في صورة Railway.
- هذه الإضافة لا تضمن تنزيل المنشورات الخاصة أو المحتوى الذي يتطلب تسجيل دخول. ملف cookies غير موجود في آخر تقرير حالة الخدمة، لذلك قد تفشل بعض منشورات Instagram المحمية أو المقيدة.
- التعديل محفوظ على فرع `fix/facebook-audio-tiktok-photo-mode-2026-12-07` ضمن PR #19؛ لم يُنشر هذا التحديث الأخير إلى Railway بعد. يجب إعادة نشر خدمة الاختبار بعد نجاح فحوص PR، ثم اختبار رابط Reel عام ورابط Pinterest Pin فيديو.
- لا تغيير في Facebook الذي ثبت نجاح الصوت فيه، ولا في TikTok أو YouTube.


### تحديث التحقق — 2026-12-07

- نُشر commit فرع الاختبار الذي يتضمن إضافة Instagram وPinterest إلى `YTDLP_PLATFORMS` على خدمة Railway الاختبارية المعزولة فقط.
- Railway deployment: `4d4bdc4b-0dc5-4144-a649-72babc58f33c` — الحالة النهائية `SUCCESS`. سجل النشر يثبت نجاح Healthcheck على `/api/status` بعد إعادة المحاولة الأولى.
- الخدمة: `nadir-downloader-test`، البيئة: `test`، والفرع: `fix/facebook-audio-tiktok-photo-mode-2026-12-07`. لا تغيير على أي خدمة إنتاج أو على موقع DZ Agent.
- ما زال يلزم اختبار تنزيل فعلي لرابط Instagram Reel عام ورابط Pinterest Pin فيديو. نجاح Healthcheck يثبت تشغيل الخدمة فقط ولا يثبت نجاح مستخرج كل منصة.


## 2026-12-07 — Instagram cookies عبر Railway Secret (اختبار معزول)

- أضيف دعم اختياري لقراءة Cookies بصيغة Netscape من متغير Railway السري `INSTAGRAM_COOKIES_BASE64`، أو `INSTAGRAM_COOKIES` متعدد الأسطر كبديل.
- تُكتب النسخة المؤقتة داخل `/tmp` بصلاحيات مقيدة (`0600`) ولا تُحفظ في Git أو في ملفات المشروع. لا تُطبع قيمة السر في السجلات أو في استجابة الحالة.
- عند عدم ضبط السر، يستمر مسار Instagram العام الحالي دون تغيير. عند وجود ملف محلي `cookies/instagram.txt` يبقى مدعوماً كخيار احتياطي.
- تعرض `/api/status` فقط ما إذا كان سر Instagram مضبوطاً، دون كشف قيمته.
- يجب إدخال قيمة السر مباشرة في Railway Variables وعدم إرسالها في المحادثة أو رفعها إلى GitHub. استخدم تصدير Netscape من جلسة Instagram موثوقة، ثم Base64 محلياً قبل إضافته إلى المتغير.
- لا تغيير في منطق Facebook أو TikTok أو Pinterest أو YouTube.
- النشر المقصود: خدمة Railway الاختبارية فقط بعد مراجعة التعديل. لا نشر على الإنتاج ولا دمج PR تلقائياً.


## Instagram downloader fallback integration test
- Integrated the public/no-cookie Instagram extractor changes into a temporary test branch based on the active Railway test baseline, preserving the newer Facebook/TikTok changes in `api/proxy.py` and `server.py`.
- InDown remains first fallback; SSSInstagram is a candidate additional public fallback, pending verification of its actual form/API flow and MP4/audio response.
- No cookies, login, production deployment, or main-branch merge.


## 2026-12-07 — Live public Instagram Reel verification
- Tested the user's public Reel URL against the isolated Railway test service using the anonymous/no-cookie route.
- First live attempt returned three CDN candidates, but the first media request returned HTTP 403. Root cause: the Instagram CDN URL regex excluded ampersands and could truncate signed query parameters.
- Fixed the CDN URL pattern to preserve ampersands and signed query parameters in commit `da385a29f924c8cbb0168c5b250e9a51678eed4c`.
- Retest passed: API returned HTTP 200 and three links; selected CDN URL returned HTTP 200 with `video/mp4`; downloaded 2,976,664 bytes; FFprobe confirmed both video and audio streams.
- SSSInstagram page returned HTTP 200, but its HTML response exposed no static form or external script tags to the simple form inspector. It was not integrated because InDown succeeded after the URL parsing fix.
- Restored the existing Railway test service to its exact prior source: branch `fix/facebook-audio-tiktok-photo-mode-2026-12-07`, pinned commit `1aaf9c213ab9ffac180e648bf93d48e310bb8fd9`; restore deployment reached SUCCESS and healthcheck passed.
- No production service, `main` branch, DZ Agent integration, or user Instagram cookies were changed.

## 2026-12-07 — تقييم بدائل Instagram الإضافية
- فُحص ReelsDl؛ الصفحة تعرض أداة تنزيل للمستخدم، لكن لم نعثر على API موثقة للاستخدام البرمجي، لذلك لم يُدمج.
- جُرّبت مكتبة parth-dl==1.2.1 على رابط Reel العام الذي أرسله المستخدم من GitHub Actions دون Cookies أو تسجيل دخول.
- الاختبارات البرمجية الستة نجحت، لكن الاستخراج الحي فشل بعد محاولات متكررة برد Instagram HTTP 401 Unauthorized.
- أزيلت مكتبة parth-dl وكودها واختباراتها المؤقتة من فرع الاختبار؛ لم تُترك كاعتماد للمشروع.
- يبقى InDown هو المسار الاحتياطي الذي سبق إثبات نجاحه على نفس Reel بالفيديو والصوت، مع الحفاظ على معاملات CDN الموقعة.
- لم يتم نشر أي من هذه التغييرات على Railway أو الإنتاج، ولم يتم دمجها في main.


## 2026-12-07 — Instagram live proxy routing fix
- Root cause: the Cloudflare Worker calls Railway `/api/proxy`; that route sent Instagram directly to yt-dlp, bypassing the verified public/no-cookie InDown/Snapinsta/Instasave extractor used by `extract_video_info`.
- Added an Instagram-only route in `server.py`: call `extract_video_info`, accept only HTTPS CDN URLs approved by the existing Instagram domain allowlist, then stream through the existing direct proxy (which also validates the final redirect URL).
- All non-Instagram platform routing remains unchanged; TikTok, Facebook, Pinterest, Twitter and YouTube retain their existing handlers.
- No Instagram cookies or login credentials are used by this route.
- Added this branch to the existing Python syntax/test workflow; the next push triggers the CI run.
- Prepared on branch `fix/instagram-proxy-route-2026-12-07`; Railway source switch/deploy is the release step after code and CI checks.


## 2026-12-07 — التحقق الصحيح من نتيجة تحديث yt-dlp
- إصلاح آلية التحديث التلقائي للتحقق من `returncode` لأمر `python -m yt_dlp --update` قبل إعلان أن الإصدار الحالي هو الأحدث.
- عند فشل أداة التحديث المدمجة، ينتقل النظام إلى مسار `pip install --user -U yt-dlp` الموجود مسبقاً.
- التحقق من رمز خروج pip قبل إعادة تحميل رقم الإصدار أو تسجيل نجاح التحديث؛ عند الفشل تسجل حالة خطأ واضحة بدلاً من نجاح زائف.
- لم تتغير مسارات تنزيل YouTube أو Facebook أو TikTok أو Instagram أو Pinterest أو بقية المنصات، ولم تتغير الاعتمادات أو إعدادات موارد Railway.
- التعديل محفوظ على فرع منفصل للمراجعة والاختبار. لم يتم تغيير مصدر Railway أو تنفيذ نشر؛ لا يتم النشر قبل التأكد من عدم الحاجة إلى ترقية مدفوعة أو موارد إضافية.
