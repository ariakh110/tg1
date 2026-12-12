# Handoff: market display refinement

Date: 2026-11-13
OpenSpec: openspec/changes/update-market-price-change-and-history/
Frontend BMAD contract: repository kavehmetal front, at docs/engineering/bmad-output/specs/spec-market-display-refinement/SPEC.md

## Delivered
- Domestic market rows now compare the current normalized price per kg with the latest snapshot from a prior Tehran-local date whose price differs from current. The backend also returns comparison_observed_on; rows show the comparison date. If no prior daily snapshot exists, the row stays «جدید». If prior snapshots exist but all equal current, it shows 0% / unchanged.
- Each domestic row has a chart button beside the movement badge. It opens a centered native dialog, uses the existing 7/30/90-day endpoint and SimpleMarketChart, shows current movement and baseline date, aborts stale requests, supports retry, and returns focus to the opening button.
- TTS live-board supply and demand volumes render in tonnes in desktop and mobile layouts. A source unit of 1000 kg retains its number as tonnes; direct kg values are divided by 1000. Seller-price formatting remains separate.
- Known Matched, Unmatched and Registered statuses render in Persian. Existing Persian strings remain; unrecognized Latin strings display «وضعیت نامشخص».
- No model, migration, public endpoint, provider synchronization or dependency changes were made.

## Changed code
Backend: products/market.py.
Frontend: app/lib/steelBoard.mjs, app/commodity-exchange/SteelLiveBoard.js, app/market/MarketDashboard.js, app/market/MarketPriceHistoryDialog.js.
Spec delta and tasks: openspec/changes/update-market-price-change-and-history/.

## Verification and limits
- A manual source review was performed after implementation.
- Automated tests, lint and Next.js build were not run in this implementation turn.
- OpenSpec CLI strict validation was not available in this checkout; the attempted npx openspec invocation returned “could not determine executable to run”.
- ProductPriceSnapshot still keeps one value per product, pricing basis and Tehran-local date. Multiple changes on the same day cannot be recovered; the percentage is the latest distinct daily-recorded move, not an intraday ticker.
- No release, deployment or production data change was performed.

## پیگیری دریافت بورس کالا در ۲۱ آذر ۱۴۰۵

- API سایت نشان داد دریافت خودکار روشن است و زمان‌بند اجرا دارد. تاریخ آخرین معاملات ذخیره‌شده ۱۱ آذر و آخرین دریافت موفق گزارش معاملات ۱۲ آذر بود. خطای اصلی ذخیره‌سازی روی سرور به بررسی لاگ همان سرویس نیاز دارد.
- گزارش رسمی معاملات ۴۱ ردیف زنجیرهٔ فولاد برای ۲۱ آذر برگرداند. این پاسخ در پایگاه آزمایشی دو بار با موفقیت وارد شد و تعداد ردیف‌ها ثابت ماند. ذخیرهٔ گروهی جایگزین ذخیرهٔ تک‌ردیفی شد و خطای کامل در لاگ خصوصی ثبت می‌شود. ۵۱ تست متمرکز موفق بودند.
- منبع تابلوی زنده هنگام بررسی، برای اطلاعات جلسه آرایهٔ خالی با HTTP 404 و برای عرضه‌ها آرایهٔ خالی با HTTP 200 برگرداند. دریافت‌کنندهٔ جدید پاسخ معتبرِ بدون عرضه را منتشر می‌کند و خطای واقعی دریافت را همچنان گزارش می‌کند.

### بستهٔ مشترک ۲۲ آذر ۱۴۰۵

پوشهٔ `C:/Users/aria/deploy/ime-crm-messaging-20261213` اصلاح دریافت بورس کالا و اجازهٔ ارسال تکی CRM را در سه فایل فرانت، بک‌اند و اسکریپت راه‌اندازی جمع می‌کند. فایل‌ها را در حالت Binary به `/home/deploy/kavehmetal-release/` منتقل کنید. این بسته جایگزین بستهٔ جداگانهٔ `ime-auto-sync-recovery-20261212` است.

```bash
cd /home/deploy/kavehmetal-release && sudo systemd-run --unit=tirexa-ime-crm-messaging-20261213 --collect /bin/bash "$PWD/deploy-ime-crm-messaging-20261213.sh" && sudo journalctl -u tirexa-ime-crm-messaging-20261213 -n 40 -f
```

`IME_CRM_DEPLOY_EXIT=0` وضعیت نصب را نشان می‌دهد. `IME_HISTORY_REFRESH=updated` و `IME_LAST_CONFIRMED_TRADE_DATE` نتیجهٔ دریافت گزارش و آخرین تاریخ معاملات تأییدشده را ثبت می‌کنند.

بک‌اند بسته از کامیت `56a096e` و فرانت از `a4d6e30` ساخته شده‌اند. تغییرات تقویم و APK مستقل‌اند. اعتبارسنجی محلی اعمال بسته روی نسخهٔ پیشین و نسخهٔ دارای تقویم، اجرای تکراری، حفظ ویرایش غیرهم‌پوشان و توقف در صورت تعارض را بررسی کرد. بسته به مهاجرت دیتابیس نیاز ندارد. اجرای واقعی روی سرور هنوز تأیید نشده است.

## Next action
Review the market pages locally. Run the relevant backend/frontend verification before packaging or deployment.
