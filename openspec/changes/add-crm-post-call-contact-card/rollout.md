# انتشار کارت ارتباطی CRM

ترتیب انتشار، بک‌اند و migration سپس پنل وب و نسخهٔ Android/iOS است. تغییر اسکیما در
customers.0013_crm_contact_card است. فرانت از تنظیمات عمومی سایت لینک‌ها را می‌خواند.
بستهٔ WinSCP در `C:/Users/aria/deploy/crm-contact-card-20261202` آماده است. سه فایل زیر را
در حالت Binary به `/home/deploy/kavehmetal-release/` منتقل کن.

- `crm-contact-card-20261202-backend.tar.gz`
- `crm-contact-card-20261202-frontend.tar.gz`
- `deploy-crm-contact-card-20261202.sh`

فرمان واحد PuTTY

```bash
cd /home/deploy/kavehmetal-release && sudo systemd-run --unit=tirexa-crm-contact-card-deploy-20261202 --collect /bin/bash "$PWD/deploy-crm-contact-card-20261202.sh" && sudo journalctl -u tirexa-crm-contact-card-deploy-20261202 -n 40 -f
```

خروجی موفق `CRM_CONTACT_CARD_DEPLOY_EXIT=0` است. Ctrl+C پنجرهٔ دنبال‌کردن لاگ را
می‌بندد. دیپلوی در systemd با قطع PuTTY ادامه دارد.

اسکریپت SHA-256 هر دو آرشیو را با هش داخل خودش تطبیق می‌دهد. بک‌آپ PostgreSQL و
فایل‌های قبلی بک‌اند در مسیر خصوصی `/srv/tirexa/release-backups/` می‌ماند. اسکریپت بعد
از بررسی نصب بودن 0012، فقط 0013 را اعمال می‌کند و پیش از انتشار فرانت پاسخ API جدید
و محافظت مسیر CRM را بررسی می‌کند. فرانت در یک پوشهٔ موقت ساخته می‌شود و با کاربر
واقعی سرویس شروع می‌شود. در صورت شکست بررسی سلامت فرانت، helper سایت نسخهٔ قبلی
فرانت را برمی‌گرداند.

نسخهٔ بسته‌شدهٔ Next.js برابر 16.4.6 است. نسخهٔ پیشین 16.4.2 در محدودهٔ هشدارهای
رسمی Vercel بود. اگر سرور Next.js هم‌نسخه یا جدیدتر دارد، اسکریپت فایل‌های وابستگی
همان نسخهٔ سرور را انتخاب می‌کند. [هشدار رسمی Vercel](https://github.com/vercel/next.js/security/advisories/GHSA-pc58-hwjq-p385)

بعد از نتیجهٔ موفق، [APK اندروید ۱٫۲٫۱](<C:/Users/aria/Documents/DEV/platform/kavehmetal mobile/build/app/outputs/flutter-apk/kavehmetal-crm-1.2.1-arm64.apk>) را روی گوشی نصب کن.

## نتیجهٔ بررسی بسته

۱۱ تست Django روی بک‌اند ساخته‌شده از آرشیو گذشت. فرانت نیز از آرشیو نهایی با
نصب تازهٔ وابستگی‌ها و Next.js 16.4.6 ساخته شد. ممیزی npm برای وابستگی‌های اجرایی
صفر مورد گزارش کرد. صحت هر دو SHA-256، نحو Bash و انتخاب نسخهٔ Next.js در سه
حالت نسخهٔ قدیمی، نسخهٔ جدیدتر و اختلاف وابستگی بررسی شد. این گزارش، بررسی بسته پیش از انتشار روی سرور را ثبت می‌کند. نسخهٔ ۱٫۲٫۱ روی OnePlus نصب شده است.

## پردازش پیام

- ارسال در مسیر موجود tirexa-inquiry-notices.timer انجام می‌شود. در هر اجرا حداکثر سه مقصد از صف پردازش می‌شوند.
- برای پیامک، سرویس پیامک موجود در بخش «تنظیمات پنل» باید فعال باشد.
- پیامک شمارهٔ شرکت و لینک https://kavehmetal.com/contact را دارد. لینک عمومی تلگرام و بله از تنظیمات کانال بازار و لینک واتساپ از شمارهٔ عمومی شرکت می‌آید. در صورت نیاز می‌توان لینک‌های CRM_CARD_TELEGRAM_URL، CRM_CARD_BALE_URL و CRM_CARD_WHATSAPP_URL را در محیط سرویس جایگزین کرد.
- برای تحویل تلگرام، یک ربات اختصاصی با CRM_CARD_TELEGRAM_BOT، CRM_CARD_TELEGRAM_TOKEN و CRM_CARD_TELEGRAM_WEBHOOK_SECRET تنظیم کن. مقدار سوم یک رشتهٔ تصادفی ۳۲ تا ۲۵۶ حرفی از حروف لاتین، ارقام، زیرخط و خط تیره است. پس از بالا آمدن API، با محیط سرویس و Python همان بک‌اند فرمان manage.py configure_contact_card_telegram را یک بار اجرا کن. فرمان webhook همین ربات را تنظیم می‌کند.
- برای ارسال مستقیم، مدیر کل از Django admin فقط جفت شماره و chat_id خصوصی‌ای را ثبت می‌کند که از قبل برای همان مشتری و همان ربات تأیید شده است. دعوت یک‌بارمصرف در پیامک، اتصال دائمی ایجاد نمی‌کند.
- وضعیت «نتیجه نامشخص» به‌صورت خودکار دوباره ارسال نمی‌شود. ابتدا رسید ارائه‌دهنده را با گزارش CRM تطبیق بده.

## اجرای دوبارهٔ اصلاح پیامک با اسکریپت r2

اجرای اولیه در آماده‌سازی نسخهٔ موقت `messaging/models.py` متوقف شد. هش هر
دو آرشیو روی سرور تأیید شده بود و فایل زنده یا migration به مرحلهٔ اجرا نرسید.

اگر همان دو آرشیو در `/home/deploy/kavehmetal-release/` هستند، فقط
`C:/Users/aria/deploy/crm-card-sms-receipts-20261203-r2/deploy-crm-card-sms-receipts-20261203-r2.sh`
را با WinSCP در همان مسیر و حالت Binary آپلود کن. نسخهٔ r2 در صورت اختلاف
`messaging/models.py` یا `messaging/serializers.py`، تغییر لازم را بر اساس ساختار
کلاس تنظیمات روی کپی موقت همان فایل اعمال می‌کند. اجرای دوباره و حفظ محتوای
محلی در تست نسخه‌های متفاوت این دو فایل بررسی شد.

```bash
cd /home/deploy/kavehmetal-release && sudo systemd-run --unit=tirexa-crm-card-sms-receipts-20261203-r2 --collect /bin/bash "$PWD/deploy-crm-card-sms-receipts-20261203-r2.sh" && sudo journalctl -u tirexa-crm-card-sms-receipts-20261203-r2 -n 40 -f
```

خروجی موفق `CRM_CARD_RECEIPT_DEPLOY_EXIT=0` است.

## انتشار اصلاح پیامک در ۳ دسامبر ۲۰۲۶

سه فایل پوشهٔ `C:/Users/aria/deploy/crm-card-sms-receipts-20261203` را با WinSCP
در حالت Binary به `/home/deploy/kavehmetal-release/` منتقل کن.

- `crm-card-sms-receipts-20261203-backend.tar.gz`
- `crm-card-sms-receipts-20261203-frontend.tar.gz`
- `deploy-crm-card-sms-receipts-20261203.sh`

```bash
cd /home/deploy/kavehmetal-release && sudo systemd-run --unit=tirexa-crm-card-sms-receipts-20261203 --collect /bin/bash "$PWD/deploy-crm-card-sms-receipts-20261203.sh" && sudo journalctl -u tirexa-crm-card-sms-receipts-20261203 -n 40 -f
```

خروجی موفق `CRM_CARD_RECEIPT_DEPLOY_EXIT=0` است. این بسته پیش‌نیازهای
`customers.0013` و `messaging.0019` را بررسی می‌کند و فقط `messaging.0020` را
اعمال می‌کند. اسکریپت قبل از انتشار، تغییرات را روی نسخهٔ موقت فایل‌ها اعمال می‌کند
و از PostgreSQL و سورس فعلی بک‌اند پشتیبان می‌گیرد. سپس فرانت را با helper موجود
سایت و بررسی سلامت منتشر می‌کند.

۲۳ تست Django از روی بسته، شامل رسید پیامک و کمپین بله، موفق بود. ساخت فرانت
از روی بسته، ESLint، ممیزی وابستگی‌های اجرایی و تطبیق SHA-256 گذشتند.
اعمال دوبارهٔ اصلاح و حفظ تغییرهای خارج از محدودهٔ آن در محیط آزمایشی بررسی شد.
اجرای PuTTY روی سرور هنوز انجام نشده است.

## متن کارت و رسید کاوه‌نگار

پس از انتشار اصلاح رسید و اجرای migration پیام‌رسانی 0020، متن کارت از
«پیام‌رسانی و کمپین‌ها ← تنظیمات پنل ← متن کارت ارتباطی CRM» قابل ویرایش است.
فیلد خالی متن پیش‌فرض را می‌فرستد. کارت‌های ثبت‌شده نسخهٔ متن زمان ثبت را نگه می‌دارند.

«پذیرفته‌شده توسط کاوه‌نگار» یعنی شناسهٔ پیام ثبت شده است. رسید کاوه‌نگار وضعیت صف
سرویس، ارسال به اپراتور و تحویل یا عدم تحویل را جدا می‌کند. در تاریخچهٔ هر کارت،
استعلام با شناسهٔ همان پیامک کار می‌کند. استعلام پیام را دوباره نمی‌فرستد.
وب‌هوک وضعیت کاوه‌نگار، در صورت اتصال، همان رسید را به‌روز می‌کند.

## مسیر بررسی

روی یک پروندهٔ آزمایشی، با دو شمارهٔ تحت اختیار تیم، پیامک و پیش‌نویس واتساپ را
با مقصدهای متفاوت ثبت کن. مقصد پیامک، چت واتساپ، سابقهٔ جداگانه و ثابت ماندن شمارهٔ
اصلی را بررسی کن. پس از اتصال ربات اختصاصی، دعوت تلگرام را با Start در همان حساب تست کن.
تماس تأییدشدهٔ آفلاین باید بعد از اتصال یک درخواست کارت ایجاد کند.
