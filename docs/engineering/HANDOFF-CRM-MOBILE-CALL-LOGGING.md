# تحویل: اپ موبایل ثبت تماس CRM

## هدف و وضعیت

ساخت همراه Flutter برای Android و iOS تا کارشناس تماس را دستی ثبت کند، نتیجه را با رضایت صریح به CRM بفرستد و در صورت نیاز کار پیگیری بسازد. طرح محصول، معماری، UX و Spec/OpenSpec با انتخاب‌های مالک هماهنگ شده‌اند. پیاده‌سازی بک‌اند، پنل وب و سورس Flutter در مسیر مستقل محلی انجام شده؛ هنوز deploy یا build موبایل انجام نشده است.

## تصمیم‌های قطعی مالک

- `CRM_SALES` نقش داخلی جدا از `SELLER` بازارگاه است. کارشناس فقط مشتری‌های واگذارشده و کارهای مجاز خودش را می‌بیند.
- برای همان مشتری واگذارشده، CRM_SALES مانده و تاریخچهٔ تراکنش را فقط می‌خواند؛ ثبت/ویرایش/حذف تراکنش، پرداخت، بازپرداخت و دسترسی مالی به مشتری دیگر ممنوع است.
- Android و iOS فقط فرم دستی دارند. اپ برنامهٔ Phone/Dialer پیش‌فرض نمی‌شود، Call Log/وضعیت تماس/تاریخچهٔ دستگاه را نمی‌خواند و اعلان پس از تماس نمی‌سازد.
- سیاست نقش CRM برابر `ASK/OFF` و انتخاب اولیهٔ `ثبت/ثبت نکن` است. در `ASK` کاربر پس از تکمیل فرم، درون اپ صریحاً ثبت یا رد می‌کند. انتخاب اولیه خودش رضایت نیست؛ `OFF` ارسال موبایلی را می‌بندد.
- نقش‌های بازارگاه `BUYER` و `SELLER` به API موبایل CRM دسترسی ندارند و سیاست ثبتشان قفل و خاموش است. `CRM_SALES` از `SELLER` جداست و مجوز آن را فقط سوپرادمین می‌دهد.
- خلاصهٔ تماس را کاربر می‌نویسد. اقدام و موعد بعدی اختیاری است. تماس صوتی، فهرست مخاطبین و پیام خودکار SMS/Bale خارج از دامنه‌اند.

## قراردادهای طراحی

- BMAD Spec: `docs/engineering/bmad-output/specs/spec-crm-mobile-call-logging/SPEC.md`
- OpenSpec: `openspec/changes/add-crm-mobile-call-capture/`
- معماری: `docs/engineering/bmad-output/planning-artifacts/architecture/architecture-KavehMetal-2026-11-10/ARCHITECTURE-SPINE.md`
- PRD: `docs/engineering/bmad-output/planning-artifacts/prds/prd-KavehMetal-CRM-Mobile-Calls-2026-11-10/prd.md`
- UX و mockupها در checkout فرانت‌اند: `../kavehmetal front/docs/engineering/bmad-output/planning-artifacts/ux-designs/ux-KavehMetal-2026-11-10/`
- مسیر مستقل Flutter: `C:\Users\aria\Documents\DEV\platform\kavehmetal mobile` (هم‌سطح و خارج از هر دو مخزن بک‌اند و فرانت‌اند)

## پیاده‌سازی انجام‌شده

- نقش `CRM_SALES`، واگذاری مشتری و تاریخچهٔ آن، APIهای مستقل و محدود موبایل، سیاست نسخه‌دار ثبت تماس، صف بررسی مدیر و اتصال به `CustomerActivity`/`CrmTask` اضافه شدند.
- migrationهای جدید: `accounts/migrations/0011_alter_userrole_role.py` و `customers/migrations/0010_customer_assigned_to_crmmobilecallpolicy_and_more.py`. مشتری‌های قبلی به کارشناس خاصی تخصیص داده نشده‌اند.
- پنل وب نقش کارشناس را مدیریت می‌کند، مشتری را واگذار می‌کند، سیاست را تنظیم می‌کند و تماس‌های بی‌پیوند را به مشتری/سرنخ و کار بعدی وصل یا رد و پاک‌سازی می‌کند.
- پروژهٔ Flutter مستقل شامل ورود JWT، فهرست و جزئیات مشتری، مانده و تراکنش فقط‌خواندنی، کارهای خود کاربر، ثبت دستی تماس، تأیید در هر بار، پیش‌نویس و صف رمز‌شده است.
- ثبت UUID-idempotent است. نقش CRM_SALES فقط مشتری‌های واگذارشده و کارهای خودش را می‌خواند؛ ثبت تماس برای مشتری خارج از دامنه به صف بررسی مدیر می‌رود.
- پرچم قدیمی `is_staff` دسترسی CRM_SALES را گسترش نمی‌دهد: مجوزهای API عمومی و KYC از scope نقش استفاده می‌کنند و middleware ورود این نقش به Django Admin سراسری را می‌بندد.
- مسیر اپ: `C:\Users\aria\Documents\DEV\platform\kavehmetal mobile`.

## Workflow و بررسی

- مالک برنامهٔ اجرایی به‌روزشده را تأیید کرده و پیاده‌سازی طبق آن انجام شده است. سورس موبایل بیرون هر دو ریپو قرار دارد.
- `python manage.py check`، `py_compile` فایل‌های تغییرکردهٔ بک‌اند و `git diff --check` در هر دو ریپو پاس شدند. ESLint فایل‌های CRM موبایل، واگذاری مشتری، کاربران، API و navigation پاس شد.
- `makemigrations --check --dry-run` تغییر تازه‌ای پیدا نکرد؛ اتصال PostgreSQL محلی برقرار نبود، پس بررسی سازگاری تاریخچهٔ دیتابیس انجام نشد.
- ESLint روی همهٔ فایل‌های تغییرکرده پنج خطای موجود در `AdminDashboardPage.js` نشان می‌دهد: یک `react-hooks/static-components` در CategoryVisual و چهار `react-hooks/set-state-in-effect` در effectهای داشبورد/محصول/سفارش. این بخش‌ها به پیاده‌سازی موبایل مربوط نیستند.
- تست محصول، build موبایل و QA مرورگر اجرا نشدند.
- Flutter SDK در محیط حاضر نیست؛ پوشه‌های میزبان Android/iOS و خروجی نصب‌شدنی هنوز تولید نشده‌اند. راه‌اندازی میزبان و تنظیم Android backup/INTERNET در README اپ آمده است.
- هیچ build امضاشده، انتشار یا deploy انجام نشده است. migrationها باید ابتدا در سرور با روال مصوب KavehMetal اجرا شوند.

## گام بعد

پس از بازبینی تغییرات و آماده‌شدن Flutter SDK، پوشه‌های میزبان را بساز، Android backup را طبق راهنمای اپ ببند و APK را بساز. ابتدا migrationهای backend را با دستورهای PuTTY مصوب منتشر کن، سپس پنل وب و اپ را با API `https://kavehmetal.com/api` به محیط staging وصل و بررسی کن. ساخت/امضای iOS به macOS/Xcode نیاز دارد.

## وضعیت بیلد و بسته انتشار (۲۰۲۶-۱۱-۱۰)

- فرمان flutter build apk --release --dart-define=API_BASE_URL=https://kavehmetal.com/api اجرا شد و به علت نبود Android SDK متوقف شد. flutter doctor -v همین را تأیید کرد؛ adb هم نصب/قابل‌دسترسی نیست و flutter devices فقط Windows، Chrome و Edge را نشان داد.
- پس از اجرای build ناموفق، exclusionای که Flutter خودکار به analysis_options.yaml افزوده بود حذف شد و تنظیم اصلی فایل حفظ شد.
- درخواست بدون توکن به https://kavehmetal.com/api/v1/crm/mobile/me/ پاسخ HTTP 404 داد؛ API هنوز روی سرور منتشر نشده است.
- بسته‌های backend.tar.gz و frontend.tar.gz به‌همراه update.sh و SHA256SUMS در C:\Users\aria\deploy\crm-mobile-call-logging-20261110-192101 آماده شدند. این snapshot از working treeهای تغییرکرده ساخته شده، نه از commitهای شاخه. بسته شامل تغییرهای CRM محلیِ موجود در هر دو repo است؛ فقط feature موبایل نیست. .env*، دیتابیس محلی، کلیدها، logها، cache و خروجی‌های build حذف شده‌اند.
- بررسی release version فرانت با node ops/check_release_security.mjs پاس شد. تست محصول اجرا نشد؛ deploy هم انجام نشده است.
- راهنمای WinSCP و PuTTY داخل UPLOAD-README.fa.md و checksumهای واقعی در SHA256SUMS هستند.
- ساخت APK برای OnePlus Nord N10 5G پس از نصب Android SDK/Platform-Tools و پذیرش شخصی مجوزهای Android باقی است. APK داخلی با debug signing ساخته می‌شود؛ گوشی در این مرحله با ADB شناخته نشده است.
## گزارش انتشار از مالک (۲۰۲۶-۱۱-۱۰)

- مالک گزارش داد migrationهای هر دو اپ با موفقیت اعمال شدند، backend دوباره بالا آمد و active شد، market timer active است و ۹۰ snapshot روزانه ساخته شد.
- updater هنگام اجرای install_inquiry_timer.sh با خطای نام گزینهٔ set متوقف شد. بررسی snapshot محلی CRLF را در install_inquiry_timer.sh و install_channel_posts_timer.sh تأیید کرد؛ دومی هنوز اجرا نشده بود. انتشار frontend و smoke checkهای updater در انتظار ادامه‌اند.
- دستورهای ادامه در C:\Users\aria\deploy\crm-mobile-call-logging-20261110-192101\CONTINUE-PUTTY.fa.md هستند. آن‌ها فقط line ending این دو اسکریپت را در سرور اصلاح می‌کنند، timerها را فعال می‌کنند، سرویس‌های Celery نصب‌شده را restart می‌کنند و updater فرانت را با آرشیو از قبل آپلودشده اجرا می‌کنند.
## اصلاح روش ادامهٔ PuTTY (۲۰۲۶-۱۱-۱۰)

- کاربر گزارش داد نشست PuTTY هنگام اجرای فرمان ادامه بسته می‌شود. فرمان قبلی در صورت شکست تشخیص مسیر Python، exit 1 داشت و می‌توانست shell تعاملی را ببندد؛ علت قطعی هنوز از log سرور معلوم نیست.
- اسکریپت LF در C:\Users\aria\deploy\crm-mobile-call-logging-20261110-192101\continue-crm-deploy.sh ساخته شد. آن را با nohup اجرا می‌کنند تا قطع PuTTY، اجرای timer/frontend را متوقف نکند؛ خروجی به continue-crm-deploy.log می‌رود. راهنما در CONTINUE-PUTTY.fa.md جایگزین شد.
- اجرای اسکریپت، تولید APK یا تکمیل deploy را هنوز تأیید نمی‌کند؛ log نهایی سرور باید نتیجه را نشان دهد.

## نتیجهٔ ادامهٔ انتشار گزارش‌شده (۲۰۲۶-۱۱-۱۰)

- log اجرای ادامه، فعال‌سازی timerها و رسیدن به deploy فرانت‌اند را نشان داد. صفحهٔ اصلی، APIهای عمومی، market/IME/global و صفحه‌های IME/global همگی HTTP 200 دادند؛ Django Admin با 308 پاسخ داد.
- سپس `curl: (92) HTTP/2 stream 1 was not closed cleanly: PROTOCOL_ERROR` رخ داد و trap اسکریپت `CRM MOBILE CONTINUATION FAILED (exit 92)` نوشت. updater قدیمی برای host میراثی `kavex.ir` انتظار redirect `301` داشت، در حالی که Nginx فعلی آن را به vhost پیش‌فرض و `return 444` می‌فرستد؛ بستن اتصال زیر HTTP/2 با curl `92` دیده شد. درخواست دستی IP خام و درخواست SNI دامنه با `Host` برابر IP نیز با `curl (56)` و HTTP `000` بسته شدند.
- مالک تأیید کرد `tirexa-backend`، `tirexa-frontend`، `tirexa-inquiry-notices.timer` و `tirexa-channel-posts.timer` همگی `active` هستند. بررسی عمومی از میزبان توسعه: صفحهٔ اصلی `200` و `GET /api/v1/crm/mobile/me/` بدون توکن `401`؛ route موبایل در production در دسترس است.
- مالک پیکربندی Nginx را نشان داد: default HTTP/HTTPS vhost با `server_name _; return 444;` عمدی است. تست IP که با `curl (56)` و HTTP `000` تمام می‌شود رفتار امنیتی مورد انتظار است؛ Nginx نباید برای Host ناشناخته redirect یا proxy کند. هیچ تغییر Nginx لازم نیست.
- چک host ناشناخته در `ops/manual_deploy/update.sh` و updater محلی بسته اصلاح شد تا رد شدن IP خام و `kavex.ir` توسط `return 444` را موفق بشمارد؛ `SHA256SUMS` بسته به‌روز است. نسخهٔ updater اصلاح‌شده روی production نصب نشده و deploy مجدد لازم نیست.
- مالک تأیید کرد چهار unit شامل backend، frontend و دو timer همگی `active` هستند. سایت عمومی `200` و endpoint موبایل بدون توکن `401` است؛ CRM موبایل در production قابل دسترسی است.
- ممیزی کد timerها: هر دو systemd timer محلی و هر دقیقه اجرا می‌شوند و listener ورودی نیستند. `dispatch_purchase_inquiry_notices` حداکثر ۳۰ notice در هر tick پردازش می‌کند و فقط با تنظیم Bale/مقصدهای خصوصی می‌فرستد؛ فرم عمومی قبل از ساخت inquiry برای هر IP پنج درخواست در دقیقه و ۳۰ در روز و برای هر تلفن سقف/فاصلهٔ جدا دارد. `dispatch_channel_posts` با `channel_posts_enabled=False` پیش‌فرض هیچ پستی نمی‌فرستد و در هر tick حداکثر پنج schedule موعدرسیده را می‌گیرد. با این حال backlog inquiry می‌تواند برای هر مقصد خصوصی پیام‌های پشت‌سرهم ایجاد کند؛ اگر این دو قابلیت برای کسب‌وکار لازم نیست، timerها را موقتاً disable کن.
- OpenSpec فعلی هنوز برای origin IP redirect `301` می‌خواهد، ولی سیاست Nginx تولید `444` است. این اختلاف مستند شده؛ Nginx را تضعیف نکن. APK هنوز ساخته/نصب نشده است.

## نتیجهٔ بررسی سیاست Nginx (۲۰۲۶-۱۱-۱۰)

- vhost پیش‌فرض HTTP و HTTPS با `server_name _; return 444;` درخواست host ناشناخته را بدون پاسخ HTTP می‌بندد. `curl HTTP 000` همراه exit `52`/`56` برای IP مبدأ و host ناشناخته با این سیاست سازگار است؛ درخواست HTTPS با SNI دامنهٔ اصلی و `Host` برابر IP هم به host پیش‌فرض می‌افتد. این نتیجه خطای سرویس یا دلیل تغییر Nginx نیست.
- Smoke check updater قبلی برای `kavex.ir` انتظار redirect `301` داشت و بستن عمدی اتصال را با HTTP/2 به خطای curl `92` تبدیل می‌کرد. راهنمای PuTTY و updater محلی حالا رد شدن origin IP و host ناشناخته توسط vhost پیش‌فرض را انتظار دارند. هیچ تغییری روی سرور/Nginx انجام نشد؛ با توجه به فعال بودن backend، frontend و timerها، deploy مجدد لازم نیست.
- timerهای inquiry و channel-post هر دقیقه dispatcher محلی را اجرا می‌کنند و listener عمومی نیستند؛ ارسال خروجی‌شان به backlog و تنظیمات بستگی دارد. توقف‌شان بدون تأیید مالک انجام نشد.

## متمم قابلیت‌های فروش و انتخاب تماس اخیر (۲۰۲۶-۱۱-۱۱)

این متمم تصمیم قدیمی «عدم دسترسی به Call Log» را برای خواستهٔ تازهٔ مالک اصلاح می‌کند: Android هنگام لمس دکمه و پس از درخواست دسترسی، تا ۵۰ تماس آخر را فقط برای پرکردن فرم دستی می‌خواند؛ ثبت به CRM هنوز تأیید جداگانه می‌خواهد. iOS ورود دستی دارد. READ_CALL_LOG در Android hard-restricted است و نصب‌کننده باید آن را allowlist کند؛ fallback دستی همیشه باقی می‌ماند.

همچنین مشتری ویژه به‌صورت per-user، تماس مستقیم Android پس از درخواست مجوز CALL_PHONE با fallback به شماره‌گیر، WhatsApp/Telegram، لینک‌های ذخیره‌شدهٔ Bale/Rubika و ثبت فعالیت بازاریابی با follow-up اختیاری اضافه شدند. ارسال پیام/فایل خودکار نمی‌شود. جزئیات API، migration و وضعیت انتشار در HANDOFF-CRM-MOBILE-SALES-ACTIONS.md است؛ migration customers.0011 هنوز روی سرور اعمال نشده.