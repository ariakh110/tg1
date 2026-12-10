# بازبینی انطباق نهایی با Spec: ثبت سریع تماس CRM

## نتیجه: pass

بررسی دستی در برابر `openspec/changes/add-crm-phone-intake/specs/customer-crm/spec.md` انجام شد؛ بازبینی اولِ ناموفق در `crm-phone-intake-spec-review.fa.md` نگه داشته شده و اصلاح مقصد موعد در implementation اعمال شد.

## تطبیق سناریوها

- **تماس مشتری موجود:** lookup و endpoint هر دو شمارهٔ نرمال‌شده را دقیق تطبیق می‌دهند؛ API فقط Activity و Task می‌سازد و دادهٔ اصلی Customer را تغییر نمی‌دهد.
- **تماس مشتری تازه:** نام لازم است؛ Customer با source ورودی ساخته می‌شود، Activity جهت inbound می‌گیرد و Task داخلی با کلید idempotency ثبت می‌شود.
- **موعد خالی:** triggerهای `phone_intake` و `phone_intake_new` در دسته‌بندی فعلی work queue به `unscheduled` می‌روند؛ موعد تعیین‌شده با bucket زمانی موجود دسته‌بندی می‌شود.
- **Retry:** `CrmTask.idempotency_key` یکتا است؛ تکرار UUID پاسخ Task/Customer قبلی می‌دهد. در رقابت هم‌زمان، خطای unique پس از rollback به پاسخ replay تبدیل می‌شود.
- **فرصت نامرتبط:** تطبیق customer درون transaction انجام می‌شود؛ خطا Activity، Customer تازه و Task را rollback می‌کند.
- **اتصال سفارش سایت:** انتخاب فرصت همان مشتری بررسی می‌شود و task `source_order_id` را از opportunity موجود می‌گیرد؛ فیلد سفارش نوشته نمی‌شود.
- **موضوع تازه:** CrmOpportunity دستی با تاریخچهٔ مرحله ساخته و به Activity و Task متصل می‌شود؛ automation بعد از commit task عمومی دوم نمی‌سازد.
- **پیام بیرونی:** هیچ سرویس messaging از مسیر intake فراخوانی نمی‌شود.
- **رابط:** فرم فقط در صف اصلی CRM است؛ label، RTL، حالت جست‌وجو/خطا/ثبت، حفظ ورودی در خطا و بارگذاری مجدد صف در کد دیده شد.

## محدودیت

این بررسی دستی و توسط نویسنده است. تست رفتاری خودکار اجرا نشده؛ strict validation هم به‌دلیل نبود CLI اجرا نشد. بررسی ساختاری ۳ requirement و ۸ scenario موفق بود.
