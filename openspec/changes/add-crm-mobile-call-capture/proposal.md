# Change: Add role-aware mobile CRM call capture

## Why

کارشناس فروش باید بتواند نتیجهٔ تماس را در اپ همراه با انتخاب خودش، مشتری مجاز و اقدام بعدی CRM پیوند دهد. فرم سریع و دامنهٔ محدود، ثبت را ساده می‌کند؛ ثبت تماس در نسخهٔ اول کاملاً دستی است و دادهٔ تلفن بدون اقدام کاربر خوانده نمی‌شود.

## What Changes

- نقش داخلی CRM_SALES را از SELLER بازارگاه جدا و تخصیص آن را محدود به سوپرادمین کن.
- مشتری را به کارشناس CRM واگذارپذیر کن و دامنهٔ همهٔ APIهای CRM، شمارنده‌ها، جست‌وجو، جزئیات و عملیات را server-side محدود کن.
- تنظیم سیاست role-based تماس در پنل مدیر: ASK/OFF با انتخاب ظاهری ثبت یا ثبت‌نکردن؛ BUYER و SELLER خاموش و قفل‌شده.
- همراه Flutter برای Android/iOS بساز: هر دو سکو از فرم دستی تماس و پرسش تأیید داخل اپ استفاده می‌کنند؛ نقش Phone/Dialer، Call Log و اعلان پس از تماس وجود ندارد.
- ثبت تماس با رضایت صریح، خلاصهٔ اجباری، اقدام بعدی اختیاری، retry آفلاین رمز‌شده و idempotency.
- تماس بی‌پیوند را به صف بررسی مدیر بفرست و امکان اتصال/واگذاری یا رد و پاک‌کردن دادهٔ شخصی بده.
- برای مشتری واگذارشده مانده و تاریخچهٔ تراکنش را فقط خواندنی به CRM_SALES نشان بده؛ عملیات مالی نوشتنی، دادهٔ مشتری دیگر، پیام بیرونی و پرداخت از دامنهٔ او خارج است.

## Impact

- **Affected OpenSpec capabilities:** customer-crm, users-roles-kyc, mobile-call-capture.
- **Backend:** accounts role/section mapping, Customer assignment, CRM querysets/serializers/actions, policy/capture models and APIs.
- **Frontend:** user-role assignment, customer assignment, role policy, and review queue remain in the frontend repository. The Flutter app is a standalone project at `C:\Users\aria\Documents\DEV\platform\kavehmetal mobile`, outside both application repositories.
- **Platform:** manual logging on Android and iOS; no default Phone/Dialer role or Call Log permission; separate signing/release.
- **Related changes:** extends existing CRM entities from add-site-native-crm-workspace, add-crm-activity-followups, and add-crm-phone-intake. Those changes remain intact; this feature adds cellular call consent, ownership scope, and role policy.
- **Breaking changes:** none intended for existing ADMIN/MARKETER API behavior; CRM_SALES is additive and must fail closed.
- **Owner decisions recorded:** Android remains manual without Phone/Dialer or Call Log access; CRM_SALES may read balance and transaction history for assigned customers only.
