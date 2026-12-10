# تحویل: ثبت سریع تماس CRM

## هدف و وضعیت

ثبت سریع تماس ورودی در صف فروش CRM و ساخت کار اقدام بعدی پیاده‌سازی محلی شد. قابلیت به‌صورت اتمیک مشتری موجود/جدید را به تماس، فرصت اختیاری و task وصل می‌کند. هنوز deploy نشده است.

## تصمیم‌های پذیرفته‌شده

- یک اپراتور؛ موعد اختیاری و بدون SLA فرضی.
- هر کار بدون موعد، حتی برای مشتری تازه، در دستهٔ «بدون موعد» تخته می‌ماند.
- تماس بیرونی خودکار یا پیامک/بله نداریم؛ کار صف داخلی است.
- موضوع تماس می‌تواند فرصت دستی بسازد یا به فرصت/سفارش متصل سایت همان مشتری لینک شود.
- وضعیت یا مبالغ `StoreOrder` از CRM نوشته نمی‌شود.
- هیچ migration نیاز نیست.

## منابع

- OpenSpec: `openspec/changes/add-crm-phone-intake/`.
- گزارش پیاده‌سازی و بررسی‌ها: `docs/engineering/reports/crm-phone-intake-implementation.fa.md`.
- زمینه: `docs/engineering/reports/crm-phone-intake-context.fa.md`.
- UX: `docs/engineering/reports/crm-phone-intake-ux.fa.md`.
- صف CRM: `app/components/admin/CrmWorkQueuePanel.js`.

## بررسی و محدودیت‌ها

- Python compile، Django system check، migration consistency، ESLint دو فایل، diff whitespace و بررسی ساختاری scenarioها پاس شدند.
- OpenSpec CLI روی PATH نبود؛ strict validation اجرا نشد.
- تست، build و browser QA اجرا نشدند؛ مرور کیفیت نویسنده‌ای بود، نه مستقل.
- هیچ provider message، commit، push یا deploy انجام نشد.
- Frontend handoff نامرتبط و فایل نامرتبط `PURCHASE_INQUIRY_CURRENT_STATE.fa.md` حفظ شدند.

## گام بعدی

ابتدا change را در مرورگر/محیط staging با دسترسی CRM ادمین بررسی کن. سپس طبق روال deploy قبلی، migration لازم نیست؛ فایل‌های backend و frontend را منتشر و فرمان‌ها را از PuTTY اجرا کن. پس از rollout می‌توان OpenSpec را آرشیو کرد.

## اصلاح پس از بازخورد تصویری (۲۰۲۶-۱۱-۰۸)

- قفل اجرای اتوماسیون فقط روی ردیف اصلی CRM نگه داشته شد تا joinهای nullable در PostgreSQL خطای `FOR UPDATE` ندهند. اجرای ناموفق موجود پس از انتشار با دکمهٔ «تلاش دوباره» قابل بازیابی است.
- برای فرم ثبت تماس، ناحیهٔ عنوان برچسب‌ها ارتفاع یکسان گرفت و ورودی‌ها عرض کامل ستون را می‌گیرند؛ در نتیجه چندخطی‌شدن متن عنوان، کنترل‌ها را از تراز خارج نمی‌کند.
- این بازبینی migration تازه‌ای اضافه نکرد. بعد از انتشار، retry دو اجرای ناموفق و تراز فرم در محیط واقعی بررسی شود؛ تست، build و browser QA این اصلاح اجرا نشده‌اند.
