---
id: SPEC-crm-mobile-call-logging
companions:
  - ../../planning-artifacts/architecture/architecture-KavehMetal-2026-11-10/ARCHITECTURE-SPINE.md
  - ../../../../../../../kavehmetal front/docs/engineering/bmad-output/planning-artifacts/ux-designs/ux-KavehMetal-2026-11-10/DESIGN.md
  - ../../../../../../../kavehmetal front/docs/engineering/bmad-output/planning-artifacts/ux-designs/ux-KavehMetal-2026-11-10/EXPERIENCE.md
  - ../../../../../openspec/changes/add-crm-mobile-call-capture/proposal.md
  - ../../../../../openspec/changes/add-crm-mobile-call-capture/design.md
  - ../../../../../openspec/changes/add-crm-mobile-call-capture/tasks.md
  - ../../../../../openspec/changes/add-crm-mobile-call-capture/specs/customer-crm/spec.md
  - ../../../../../openspec/changes/add-crm-mobile-call-capture/specs/users-roles-kyc/spec.md
  - ../../../../../openspec/changes/add-crm-mobile-call-capture/specs/mobile-call-capture/spec.md
sources:
  - ../../planning-artifacts/prds/prd-KavehMetal-CRM-Mobile-Calls-2026-11-10/prd.md
---

# ثبت تماس موبایلی در CRM کاوه‌متال

## Why

**درد عملیاتی و فرصت:** ثبت تماس مشتری امروز باید بین تماس تلفنی، پروندهٔ CRM و کار بعدی پیوند بخورد، بدون ورود دوبارهٔ داده و بدون ارسال ناخواسته. آریا و کارشناس‌های CRM باید بتوانند تماس را به انتخاب خود ثبت کنند و مدیر دامنهٔ دسترسی هر کارشناس را محدود نگه دارد.

## Capabilities

- **CAP-1**
  - **intent:** مدیر CRM_SALES را جدا از SELLER بازارگاه فعال و مشتری را واگذار کند؛ کارشناس پرونده و کارهای خودش را ببیند و مانده/تراکنش همان مشتری را فقط بخواند.
  - **success:** فهرست، جست‌وجو، جزئیات و API مالی فقط مشتری واگذارشده را برگردانند؛ هیچ مشتری دیگر یا عملیات مالی نوشتنی در دسترس CRM_SALES نباشد.
- **CAP-2**
  - **intent:** مدیر برای نقش CRM حالت ASK/OFF و انتخاب ظاهری اولیه را تعیین کند؛ کاربر در Android و iOS تماس را دستی وارد و پیش از ارسال صریحاً تأیید کند.
  - **success:** هیچ تماس یا تاریخچه‌ای خودکار خوانده نشود؛ فقط لمس ثبت بعد از نوشتن خلاصه به سرور داده بفرستد.
- **CAP-3**
  - **intent:** کاربر نتیجهٔ تماس دستی و مجاز را در CRM ثبت و در صورت نیاز اقدام داخلی بعدی بسازد.
  - **success:** هر رخداد UUIDدار حداکثر یک فعالیت و یک کار می‌سازد؛ رخداد معتبر تازه به مشتری ثبت‌کننده واگذار می‌شود و کار در صف پیگیری جاری دیده می‌شود.
- **CAP-4**
  - **intent:** مدیر یا بازاریاب مجاز بتواند تماس بی‌پیوند را بررسی کند و سیاست تماس را مدیریت کند.
  - **success:** تماس خصوصی، نامعتبر یا خارج از دامنه بدون افشای تطبیق به صف مدیر می‌رود و پس از اتصال/واگذاری یا رد، نتیجهٔ تصمیم قابل‌ردیابی است.

## Constraints

- نقش CRM_SALES داخلی و جدا از SELLER و BUYER است؛ این نقش به‌تنهایی به انبار، فروشگاه، assistant، پیام‌رسانی، کمپین یا مدیریت کامل دسترسی نمی‌دهد.
- مجوز و scope در API تعیین می‌شود: CRM_SALES فقط Customer واگذارشده، task/follow-up/opportunity خودش روی همان Customer، و مانده/transaction history همان مشتری را read-only می‌بیند.
- Android و iOS تماس را فقط از فرم دستی می‌گیرند؛ اپ Phone/Dialer پیش‌فرض نمی‌شود و Call Log، رخداد تماس یا تاریخچهٔ دستگاه را نمی‌خواند.
- صدا، مخاطبین، متن‌برداری، SMS و Bale از اپ خوانده یا بارگذاری نمی‌شوند.
- خلاصهٔ تماس لازم است؛ اقدام بعدی/موعد اختیاری است و موعد خودکار حدس زده نمی‌شود.
- ثبت آفلاین پذیرفته‌شده رمز‌شده، وابسته به حساب و retry آن idempotent است؛ رخداد در حال انتظار رضایت به سرور فرستاده نمی‌شود.
- هیچ عملیات مالی از ثبت تماس ساخته یا تغییر نمی‌کند؛ دسترسی خواندن مانده/تراکنش به مشتری‌های واگذارشده محدود است.

## Non-goals

- تشخیص خودکار تماس، خواندن Call Log یا تاریخچهٔ دستگاه، ضبط مکالمه، ساخت رونوشت یا خواندن فهرست مخاطبین.
- ارسال خودکار پیامک، Bale، کمپین یا اعلان بیرونی به مشتری.
- تبدیل اپ به CRM موازی؛ CustomerActivity و CrmTask جاری مقصد ثبت باقی می‌مانند.
- انتشار عمومی در App Store/Google Play در این نسخه؛ امضا و بازبینی فروشگاه مرحلهٔ توزیع جداگانه است.

## Success signal

در Android و iOS، کاربر فرم تماس را دستی تکمیل می‌کند و فقط پس از تأیید صریح نتیجه/پیگیری به CRM ارسال می‌شود؛ CRM_SALES فقط پرونده و کارهای خودش و مانده/تراکنش read-only مشتری واگذارشده را می‌بیند. هیچ تماس خودکار خوانده یا پیام بیرونی فرستاده نمی‌شود.

## Assumptions

- سیاست اولیهٔ نقش‌های CRM برابر ASK و پیش‌فرض ظاهری «ثبت نکن» است؛ پیش‌فرض هرگز رضایت یا ارسال نیست.
- انتخاب مالک: CRM_SALES مانده و تاریخچهٔ تراکنش مشتری واگذارشده را فقط خواندنی می‌بیند؛ هر write/refund/payment و دسترسی به مشتری دیگر ممنوع است.

## Open Questions

- مسیر توزیع نهایی Android و iOS (نصب داخلی، TestFlight یا فروشگاه) هنگام برنامه‌ریزی انتشار تعیین می‌شود.
