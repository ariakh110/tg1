# Design: CRM mobile sales actions

## Access and persistence

- Use the existing `MobileRoleAPIView` and `_customer_scope` for every preference and activity endpoint. CRM_SALES can only access a customer assigned to the authenticated user. Do not widen task, finance, or customer scope.
- Store favorite state and optional Bale/Rubika chat URLs in a unique `(user, customer)` preference row. A star is private to the signed-in CRM user.
- Record marketing touches as `CustomerActivity` with a structured channel and a unique client event UUID. If a due time is selected, atomically create a `CrmFollowUp` assigned to the authenticated user with the activity as its source.

## Routes

- `PATCH /api/v1/crm/mobile/customers/{id}/preferences/`: idempotently update `is_favorite`, `bale_chat_url`, or `rubika_chat_url`.
- `POST /api/v1/crm/mobile/customers/{id}/activities/`: record a user-reviewed marketing activity, with channel, direction, summary, result, and optional due time/note.
- Existing customer list accepts `favorites=1`; list and detail include the caller’s own favorite state and allowed phone numbers.

Chat URLs must use HTTPS and exact Bale (`ble.ir`, `web.bale.ai`) or Rubika (`rubika.ir`, `web.rubika.ir`) hosts. Plain handles are normalized to those domains. Other hosts, credentials, and non-standard ports are rejected.

## Android call history

- Add `READ_CALL_LOG`, but request it only after a user taps the picker in the manual call form. Query at most 50 recent rows (number, timestamp, duration, and call type) once; never read contacts, store the history list, synchronize it, run a receiver, or read in the background.
- The user selects one row. Copy its number/time/direction/outcome/duration into the existing encrypted local draft, label capture source `CALL_LOG`, and allow corrections. A later edit of the number changes the source to `MANUAL`.
- Keep the existing separate confirmation step. iOS does not expose a public API for a third-party app to list cellular call history, so its form stays manual.
- `tel:` opens the system dialer with the selected number; the user starts the call there. Do not request `CALL_PHONE` or become a default dialer.

## Messaging and privacy

- WhatsApp uses the official `https://wa.me/<international-number>` click-to-chat link; Telegram uses its documented `https://t.me/+<phone-number>` phone link. Availability depends on the customer’s account/privacy settings and installed app.
- Bale/Rubika use the customer chat/profile URL configured by the salesperson; no phone-number chat deep link is assumed.
- Open all links as external apps. Message and file composition/sending stay under the user’s control in those apps. Return to CRM to record the actual result.
- Call history data leaves the device only as the single selected call after the existing CRM consent confirmation. No call audio, contact list, automatic detection, or message content is collected.
