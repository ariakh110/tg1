# گزارش پیاده‌سازی: ثبت سریع تماس در صف CRM

## نتیجه

در «صف فروش CRM» دکمهٔ «ثبت تماس» اضافه شد. فرم با شمارهٔ ایرانی مشتری را از CRM پیدا می‌کند یا برای شمارهٔ تازه، نام می‌گیرد. یک ثبت، فعالیت تماس ورودی و اقدام بعدی را ثبت می‌کند؛ موضوع فروش تازه می‌تواند فرصت دستی بسازد و برای مشتری موجود، فرصت متصل به سفارش سایت قابل انتخاب است.

موعد کار اختیاری است؛ هر کار بدون موعد، برای مشتری تازه یا موجود، در «بدون موعد» قرار می‌گیرد. پیامک/بله ارسال نمی‌شود و سفارش واقعی تغییر نمی‌کند.

## قرارداد و رفتار

- `POST /crm/phone-intake/` فقط با دسترسی CRM ادمین.
- ورودی: `request_key` از نوع UUID، `phone`, `name?`, `company?`, `summary?`, `next_action`, `due_at?`, `opportunity?`, `opportunity_title?`.
- پاسخ ساخت: مشتری، activity، فرصت اختیاری، task و `replayed=false`. همان کلید دوباره فرستاده شود، کار قبلی با `replayed=true` برمی‌گردد.
- دادهٔ مشتری موجود بازنویسی نمی‌شود. ساخت‌ها در یک تراکنش‌اند؛ فرصت نامرتبط ثبت را rollback می‌کند.
- تماس ثبت‌شده، کار پیش‌فرض `customer.created` را متوقف می‌کند. برای فرصت تازهٔ همین فرم نیز automation پس از commit، task عمومی دوم نمی‌سازد.
- بازبینی انطباق اولیه نشان داد دسته‌بندی «سرنخ تازه» با معیار بدون موعد هم‌خوان نیست؛ trigger مستقل `phone_intake_new` اضافه شد تا همهٔ کارهای بدون موعد این فرم در «بدون موعد» قرار بگیرند. گزارش آن بازبینی در `crm-phone-intake-spec-review.fa.md` حفظ شده است.

## فایل‌ها

- Backend: `customers/views.py`, `customers/urls.py`, `customers/automation.py`.
- Frontend: `app/lib/crmApi.js`, `app/components/admin/CrmWorkQueuePanel.js`.
- قرارداد و روند: `openspec/changes/add-crm-phone-intake/`.
- کار اجرایی: `docs/superpowers/plans/2026-11-07-crm-phone-intake.md`.

## بررسی‌های انجام‌شده

- `python -m compileall -q customers`: موفق.
- `python manage.py check --settings=tg1.settings_test`: موفق؛ هیچ ایرادی گزارش نشد.
- `python manage.py makemigrations --check --dry-run --settings=tg1.settings_test`: `No changes detected`.
- ESLint روی دو فایل فرانت تغییرکرده: موفق.
- `git diff --check` در هر دو مخزن: موفق.
- بررسی ساختاری OpenSpec با Python: ۳ requirement و ۸ scenario؛ همهٔ requirementها scenario دارند.
- CLI `openspec` روی PATH نیست؛ `openspec validate --strict` اجرا نشد.
- به‌دلیل دستور میزبان، تست جدید اضافه یا اجرا نشد. Build و browser QA هم اجرا نشد.

## محدودیت‌ها و rollout

- مرور spec و کیفیت در همین نشست و توسط نویسنده انجام می‌شود؛ بازبین مستقل استفاده نشده است.
- وضعیت صف در مرورگر واقعی، اتصال شبکه و نقش‌های ادمین در staging بررسی نشده.
- هیچ migration، provider-send، commit، push یا deploy انجام نشد.
- کاربر اجرای فرمان‌های استقرار را در PuTTY خودش انجام می‌دهد؛ برای این تغییر دستور استقرار آماده نشده است.
