# تحویل: قابلیت‌های فروش همراه CRM موبایل

## اصلاح ثبت بازاریابی همراه CRM در ۲۳ آذر ۱۴۰۵

تابع ثبت فعالیت اکنون شناسهٔ مسیر را می‌پذیرد و یکسان بودن آن با شناسهٔ درخواست را بررسی می‌کند. کنترل دسترسی به پروندهٔ واگذارشده، مالکیت پیگیری و ثبت یک‌باره با UUID در تست تأیید شد. اصلاحیه فقط فایل `customers/mobile_api.py` را به‌روزرسانی می‌کند.

[اسکریپت انتشار](../../ops/manual_deploy/releases/deploy-crm-mobile-activity-20261214.sh) در پوشهٔ `C:/Users/aria/deploy/crm-mobile-activity-20261214` آماده است. آن را به `/home/deploy/kavehmetal-release/` منتقل کنید و در PuTTY اجرا کنید.

```bash
cd /home/deploy/kavehmetal-release && sudo systemd-run --unit=tirexa-crm-mobile-activity-20261214 --collect /bin/bash "$PWD/deploy-crm-mobile-activity-20261214.sh" && sudo journalctl -u tirexa-crm-mobile-activity-20261214 -n 40 -f
```

`CRM_MOBILE_ACTIVITY_API=ready` آمادگی API را گزارش می‌دهد. ۲۱ تست متمرکز موفق شدند. اجرای اصلاحیه روی سرور هنوز تأیید نشده است.

## تحویل اولیه

تاریخ: ۲۰۲۶-۱۱-۱۱

این تغییر ادامهٔ همراه CRM مستقل در مسیر محلی C:/Users/aria/Documents/DEV/platform/kavehmetal mobile است. انتشار backend هنوز انجام نشده است.

## رفتار جدید اپ

- مشتری ویژه برای هر کارشناس CRM جدا ذخیره می‌شود؛ flag یا صفحهٔ مشتری ویژه بین کارشناسان مشترک نیست.
- لمس موبایل یا تلفن ثابت در Android پس از اجازهٔ CALL_PHONE تماس را شروع می‌کند؛ با رد مجوز شماره‌گیر سیستم باز می‌شود. iOS پنجرهٔ تأیید خود سیستم را نشان می‌دهد. اپ default dialer نیست و تماس پس‌زمینه‌ای ندارد.
- WhatsApp از قالب رسمی wa.me با شمارهٔ بین‌المللی و Telegram از پیوند t.me/+<phone> باز می‌شوند. کاربر می‌تواند چت را باز کند و در اپ بیرونی پیام یا فایل بفرستد؛ موبایل CRM پیام/فایل نمی‌فرستد.
- Bale و Rubika به پیوند چتی نیاز دارند که کاربر در صفحهٔ مشتری ذخیره می‌کند. API فقط HTTPS و hostnameهای ble.ir/web.bale.ai برای Bale و rubika.ir/web.rubika.ir برای Rubika را می‌پذیرد. لینک، پروفایل همان کاربر و همان مشتری است.
- فرم بازاریابی کانال، جهت، نتیجه، یادداشت و زمان/یادداشت پیگیری بعدی را ثبت می‌کند. پیگیری با owner برابر کاربر جاری ساخته می‌شود.
- Android به درخواست کاربر حداکثر ۵۰ ردیف آخر Call Log را می‌خواند تا شماره/زمان/جهت را وارد draft کند. ثبت CRM همچنان نیازمند تأیید صریح است. iOS فقط ورود دستی دارد.
- این دسترسی در Android از READ_CALL_LOG استفاده می‌کند؛ مجوز hard-restricted است و installer باید آن را allowlist کند. نصب ADB ممکن است اجازه ندهد. خواندن پس‌زمینه، sync تماس‌ها، مخاطبین، صدای تماس، تماس پس‌زمینه‌ای یا ارسال خودکار پیام اضافه نشده است. CALL_PHONE فقط با لمس شمارهٔ مشتری به‌کار می‌رود.

## قرارداد API و داده

زیر route موجود mobile CRM:

- GET /api/v1/crm/mobile/customers/?favorites=1
- PATCH /api/v1/crm/mobile/customers/<id>/preferences/
  - is_favorite
  - bale_chat_url
  - rubika_chat_url
- POST /api/v1/crm/mobile/customers/<id>/activities/
  - event_uuid برای idempotency
  - customer_id، channel، direction، result، body، occurred_at
  - follow_up_at و follow_up_note اختیاری

APIها از همان scope مشتری واگذارشده استفاده می‌کنند. فعالیت و follow-up با کاربر جاری ثبت می‌شوند؛ شناسهٔ event تکراری نمی‌تواند با کاربر/مشتری دیگر استفاده شود.

Migration تازه: customers.0011_crm_mobile_sales_actions، وابسته به customers.0010. کاربر قبلاً گزارش داده accounts.0011 و customers.0010 در سرور اجرا شده‌اند؛ این migration جدید در این تغییر اعمال نشده است.

## بررسی و artifact

- Django check و py_compile موفق؛ makemigrations --check --dry-run تغییر باقیمانده پیدا نکرد. PostgreSQL محلی حاضر نبود، پس migration واقعی روی دیتابیس محلی اجرا نشد.
- Flutter analyze --no-pub موفق و Android release build ساخته شد.
- APK: C:/Users/aria/Documents/DEV/platform/kavehmetal mobile/build/app/outputs/flutter-apk/app-release.apk
- APK هنوز روی گوشی نصب نشده و به backend نیازمند customers.0011 وصل نشده است. هیچ deploy، تنظیم Nginx یا timer در این تغییر انجام نشده.
- APK فعلی با debug signing key ساخته شده؛ برای انتشار عمومی باید signing config تولیدی تعیین شود.

## اجرای انتشار

Bundle قبلی backend، snapshot قبل از API و migration بالا است و این تغییر را ندارد. برای deploy بعدی، bundle را از کد backend محلیِ جاری تولید و با روال مصوب مالک به سرور منتقل کن؛ migration customers.0011 باید در همان release اجرا شود. پس از اطمینان از فعال بودن backend، APK را روی گوشی به‌روزرسانی کن. این سند دستورهای PuTTY را جایگزین روال موجود استقرار نمی‌کند.
