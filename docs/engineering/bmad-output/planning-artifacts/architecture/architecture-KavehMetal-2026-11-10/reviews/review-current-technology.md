# بررسی انطباق فناوری و پلتفرم

بازبینی ترتیبی توسط همان مجری؛ بازبین مستقل/زیرعامل اجرا نشده است.

## نتیجه

پس از انتخاب مالک، دامنهٔ Android/iOS به فرم دستی محدود شد؛ نیازمندی‌های نسخه و انتشار که به ابزار نصب‌شده وابسته‌اند در بخش Deferred مانده‌اند.

## شواهد

- مستندات Flutter در روز طراحی stable line `3.47` و اسناد 3.47.2 را نشان می‌دهند؛ Dart `3.13` نیز release رسمی ۱۲ اوت ۲۰۲۶ است. جدول نسخه از baseline محافظه‌کار استفاده می‌کند و با نصب SDK باید patch/lockfile دوباره تثبیت شود.
- مستند Android برای `InCallService` می‌گوید نقش Phone/Dialer پیش‌فرض مستلزم شماره‌گیر و UI کامل تماس است؛ مالک این جایگزینی را نپذیرفت، پس MVP نه Telecom event capture دارد و نه نقش Dialer/Call Log را درخواست می‌کند.
- سیاست Google Play دسترسی Call Log را به default handlerهای مربوط محدود می‌کند؛ چون اپ فقط از دادهٔ دستی استفاده می‌کند، `READ_CALL_LOG` در manifest یا درخواست مجوز لازم نیست.
- مستند Apple، CallKit را برای سرویس VoIP اپ معرفی می‌کند؛ MVP ادعای دیدن تاریخچه یا metadata تماس سیم‌کارتی هیچ‌یک از دو سکو را ندارد.
- بسته‌های Flutter، Kotlin/Gradle، Android minSdk، iOS deployment target و Xcode هنوز pin نشده‌اند؛ SDK فعلاً در PATH نیست و ساختار تولیدشدهٔ Flutter وجود ندارد.

## منابع رسمی

- https://docs.flutter.dev/install/archive
- https://dart.dev/resources/whats-new
- https://developer.android.com/reference/android/telecom/InCallService
- https://developer.android.com/develop/connectivity/telecom/dialer-app
- https://support.google.com/googleplay/android-developer/answer/10208820?hl=en
- https://developer.apple.com/documentation/callkit

## اثر تصمیم مالک

- ثبت تماس روی هر دو سکو از فرم بازشده توسط کاربر انجام می‌شود؛ هیچ post-call prompt خودکاری نمایش داده نمی‌شود.
- CRM_SALES فقط balance و transaction history مشتریان واگذارشده را read-only می‌گیرد؛ دسترسی به عملیات مالی نوشتنی بخشی از طرح نیست.
