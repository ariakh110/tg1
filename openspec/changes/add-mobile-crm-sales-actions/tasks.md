## 1. Backend

- [x] 1.1 Add per-user CRM customer favorites and validated Bale/Rubika links.
- [x] 1.2 Add structured activity channels, UUID idempotency, and optional owner-scoped follow-up creation.
- [x] 1.3 Add assigned-customer-scoped mobile preference/activity APIs and favorites filtering.
- [x] 1.4 Add `customers.0011` migration and preserve existing activity data.

## 2. Flutter

- [x] 2.1 Add Android user-initiated recent-call selection (maximum 50), source attribution, and manual fallback.
- [x] 2.2 Add Android direct-call permission with dialer fallback, WhatsApp/Telegram phone links, and per-user Bale/Rubika chat-link controls.
- [x] 2.3 Add personal favorite list/filter and marketing activity/follow-up form.
- [x] 2.4 Keep finance read-only, assigned-customer boundaries, and explicit call-capture confirmation.

## 3. Handoff and verification

- [x] 3.1 Document API routes, migration order, Android permission limits, iOS behavior, and external-send boundary.
- [x] 3.2 Run Django system check and migration consistency check; run Flutter analyzer.
- [x] 3.3a Build the Android release APK for the current Flutter implementation.
- [ ] 3.3b Install and inspect on the owner’s device after backend migration is deployed; confirm whether READ_CALL_LOG is allowlisted by the installer.
- [ ] 3.4 Deploy backend migration/API with the owner’s server release process.
