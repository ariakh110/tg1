# Change: Add sales actions to the standalone CRM mobile app

## Why

The salesperson needs a short path from an assigned customer record to a call, a messenger conversation, and a recorded marketing follow-up. They also need a personal shortlist of high-priority customers.

## What Changes

- Add a per-user favorite marker and favorites-only customer filter, scoped to customers the CRM role can already see.
- Allow an Android user to request and select one of the latest 50 call-log entries while entering a CRM call. The app is not the default dialer and reads no call history in the background; call submission still requires the existing explicit CRM confirmation. iOS remains manual.
- Open the native phone dialer with the selected customer number. Open WhatsApp and Telegram by the customer’s mobile number. Store optional, host-validated Bale and Rubika links per CRM user/customer for direct profile/chat links.
- Add a CRM activity form for marketing contact outcomes. A chosen due time creates one owned CRM follow-up. The app does not send messages or files; the user sends them in the external messenger.
- Keep CRM_SALES restricted to assigned customers/tasks and financial data read-only.

## Impact

- **Affected capabilities:** customer-crm, mobile-call-capture.
- **Backend:** customer activity channel, idempotent mobile activity UUID, per-user mobile customer preference, scoped mobile APIs, `customers.0011` migration.
- **Mobile:** standalone Flutter project at `C:\Users\aria\Documents\DEV\platform\kavehmetal mobile`; Android call-log permission is requested only when the user selects call history.
- **Owner request:** «از بخش ثبت دستی ... از بین تماس‌های گرفته‌شده انتخاب کند» and «مشتری ... ویژه‌تر ... از بقیه جدا» plus one-tap phone/messenger access and marketing activity recording.
- **No external delivery:** app links only open another app/site. It never sends a message or file itself.
