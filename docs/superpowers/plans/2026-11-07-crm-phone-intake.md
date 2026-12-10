# Plan: ثبت سریع تماس ورودی CRM

**OpenSpec:** `openspec/changes/add-crm-phone-intake/`
**Scope:** دو مخزن backend و frontend؛ بدون migration، ارسال پیام یا deploy.

## قیود سراسری

- شمارهٔ یکتای `Customer.phone` بعد از نرمال‌سازی کلید تطبیق است؛ مشتری موجود را بازنویسی نکن.
- `CustomerActivity` سابقهٔ تماس و `CrmTask` اقدام صف است. همهٔ ساخت‌ها در یک transaction و replay با `request_key` idempotent باشد.
- فرصت انتخاب‌شده باید متعلق به مشتری باشد. فرصت تازه با transition history ساخته شود.
- سفارش واقعی فقط از دامنهٔ `sales` خوانده شود؛ پیام SMS/Bale ارسال نشود.
- تغییرات نامرتبط جاری فرانت در handoff و مستند خرید حفظ شود.
- به‌دلیل دستور میزبان، test جدید نساز و تست اجرا نکن؛ فقط بررسی‌های ایستا/ساختاری مجاز را ثبت کن.

## گام 1: API و ثبت اتمیک

**Files:** `customers/views.py`, `customers/urls.py`, `customers/automation.py`.

- تعریف serializer ورودی در `customers/views.py`: `phone`, `name?`, `company?`, `summary?`, `next_action`, `due_at?`, `opportunity?`, `opportunity_title?`, `request_key`.
- افزودن `CrmPhoneIntakeView.post` با مجوز `IsAdminOrActiveAdminRole` در `customers/views.py`; پاسخ JSON شامل `replayed`, مشتری، فعالیت، فرصت و کار.
- استفاده از `normalize_phone` پس از map رقم فارسی/عربی؛ شماره باید ۱۱ رقم ASCII و با 09 شروع شود.
- در `transaction.atomic`: ابتدا idempotency key را جست‌وجو، سپس `get_or_create` مشتری، ثبت فعالیت inbound، اعتبارسنجی فرصت مشتری، ساخت فرصت دستی و transition در صورت عنوان تازه، و ساخت کار با همان idempotency key.
- روی رقابت هم‌زمان برای request key، IntegrityError بیرون atomic را فقط اگر کار همان key موجود شد به پاسخ replay تبدیل کن؛ خطاهای دیگر بالا بروند.
- در اتوماسیون customer-created، اگر مشتری source تماس ورودی دارد و در همان مشتری activity تماس inbound ثبت شده، کار عمومی اولیه را نساز؛ کار صریح همین درخواست روی صف است.
- افزودن `path("phone-intake/", ...)` و خواندن URL با الگوی `/crm/phone-intake/`.

## گام 2: فرم تخته

**Files:** `app/lib/crmApi.js`, `app/components/admin/CrmWorkQueuePanel.js`.

- افزودن `createCrmPhoneIntake(payload)`.
- ساخت `QuickPhoneIntake` داخل پنل صف: CTA جمع‌شونده، label/معرفی RTL، شماره با lookup debounce و تطبیق دقیق، پیش‌نمایش read-only مشتری، فهرست فرصت‌های همان مشتری، عنوان فرصت تازه، خلاصه تماس، اقدام بعدی و موعد اختیاری.
- تولید UUID در اولین submit و نگه‌داشتن آن در retry تا موفقیت؛ جلوگیری از submit موازی؛ حفظ فیلدها در خطا؛ پس از موفقیت پاک‌سازی، اعلان و reload صف.
- اگر کار به فرصت StoreOrder لینک شد، شناسهٔ سفارش موجود را در کارت کار نمایش بده؛ هیچ نوشتنی روی سفارش انجام نده.
- موبایل تک‌ستونه، شماره LTR، focus قابل مشاهده، پیام وضعیت دسترس‌پذیر.

## گام 3: تحویل و بررسی ایستا

**Files:** OpenSpec change، `docs/engineering/reports/crm-phone-intake-implementation.fa.md`, `docs/engineering/HANDOFF-CRM-PHONE-INTAKE.md`.

- taskهای OpenSpec را مطابق واقعیت تیک بزن.
- بدون اجرای test: Python compile، Django `check`، ESLint فایل‌های تغییرکرده، `git diff --check`؛ در صورت نبودن CLI OpenSpec، ساختار سناریوها را دستی بازبینی و محدودیت را گزارش کن.
- وضعیت دو مخزن و handoffهای نامرتبط را بازبینی کن؛ چیزی commit، push یا deploy نکن.

## پوشش spec

- تماس مشتری موجود/تازه، موعد اختیاری: گام‌های 1 و 2.
- اتمیک‌بودن/replay و فرصت نامرتبط: گام 1.
- اتصال/ساخت فرصت و منع تغییر سفارش/پیام: گام‌های 1 و 2.
- خطای UX، keyboard/mobile: گام 2.
