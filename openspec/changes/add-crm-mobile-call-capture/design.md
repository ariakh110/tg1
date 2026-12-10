# Design: Mobile CRM Call Capture

## Existing domain

- Keep the Flutter source in the standalone sibling project `C:\Users\aria\Documents\DEV\platform\kavehmetal mobile`; backend and web-admin changes remain in their existing repositories.

- Reuse Django user roles and admin sections; add CRM_SALES independently of SELLER.
- Add nullable Customer.assigned_to; keep existing customers unassigned until an authorized operator assigns them.
- Reuse CustomerActivity, CrmTask, CrmFollowUp, and CrmOpportunity as CRM projections. Do not create a parallel mobile CRM.
- Add CrmMobileCallPolicy and append-only policy revisions.
- Add CrmMobileCallCapture with a unique event UUID, actor, effective CRM role, source=MANUAL, policy revision, user-entered call time, consent/receipt times, direction, optional duration/status, result summary, and resolution status.
- On rejection, redact phone, result summary, and call metadata; retain only a minimal audit tombstone.

## Authorization and resolution

- Resolve CRM scope server-side in priority order: staff/ADMIN, MARKETER, CRM_SALES, none. BUYER and SELLER do not contribute CRM scope.
- CRM_SALES may read assigned customers and its own tasks/follow-ups/opportunities only when those work items link to an assigned customer. It may also read that customer's balance and transaction history. Apply the same assignment scope to list, search, lookup, detail, finance querysets, nested serializers, aggregate, funnel, and object actions.
- Allow CRM_SALES only read-only balance/transaction operations for in-scope customers; deny payment, refund, create/update/delete transaction, messaging, assistant, campaigns, automation, and full-admin endpoints.
- Exact-number lookup for a capture must be neutral: no match response or error may reveal an unassigned or another agent's customer.
- A valid, globally new Iranian mobile can create one customer named with that number and assigned to the actor. A linked existing customer is never overwritten. Private, invalid, unassigned, and out-of-scope numbers enter PENDING_REVIEW with no customer link.
- Manager/authorized marketer resolution may link and assign once. Rejected capture personal data is redacted.

## API and transaction boundaries

- Reuse JWT and the site API origin. Mobile endpoints expose current effective CRM role/policy, assigned CRM data, and capture submit/status.
- Proposed routes: GET /v1/crm/mobile-call-policy/; POST /v1/crm/mobile-call-captures/; GET /v1/crm/mobile-call-captures/{event_uuid}/. Admin policy and manager-resolution endpoints use existing admin CRM authorization.
- The capture request carries a stable UUID, source=MANUAL, effective role code, immutable policy revision, manually entered call metadata, explicit consent time, summary, selected customer when available, and optional next-action text/due time.
- Verify the policy revision allowed ASK at consent time. The user-entered call time is informational and cannot bypass OFF. Only an explicit confirmation plus non-empty summary may write.
- In one database transaction: create capture; resolve accessible customer or create a valid new one; create CustomerActivity; optionally create one owned CrmTask. Replays return the prior capture to its actor and never create duplicates.
- A previously consented encrypted offline item may retry after policy becomes OFF only if its immutable policy revision at consent time was ASK and the CRM role is still active. A form first submitted while OFF is rejected.
- Never store audio. Never write phone numbers or summaries to logs, traces, metrics, notifications, or analytics.

## Policy and assignment UX

- Full admin controls policy per CRM role: ASK/OFF and default UI action REGISTER/DISCARD. The default only sets initial focus and is never consent.
- Initial CRM policy is ASK/DISCARD. BUYER and SELLER policy is permanently OFF.
- Superusers alone assign/revoke CRM_SALES. Admin/authorized marketer assign Customer.assigned_to from active CRM_SALES users; CRM_SALES cannot choose an owner.
- Manager review queue supports link-to-customer + assignment or reject-and-redact. Reject requires explicit confirmation.

## Mobile behavior

- Flutter owns login, assigned customer/task views, call result form, policy display, encrypted queue and retry.
- Android and iOS use the same user-opened manual call form. Do not request a default Phone/Dialer role, Telecom integration, Call Log permission, call-state access, or post-call notification.
- ASK presents a separate in-app confirmation after the result form; REGISTER sends only after an explicit tap, while DISCARD immediately removes the local draft. An unsubmitted draft expires locally after seven days.
- Store drafts and consented offline results only as authenticated ciphertext protected by Android Keystore/iOS Keychain and namespaced by site user ID. Never sync them under another account.
- Persian RTL UI follows the approved UX pair. External SMS/Bale remain manual and are not initiated by the mobile capture flow.

## Owner decisions and rollback

- **Accepted:** both mobile platforms use manual call entry; the app is not the default dialer and never reads device call history.
- **Accepted:** CRM_SALES can read balance and transaction history for assigned customers only; no financial mutations are allowed.
- Backend policy/capture and Customer assignment are feature-gated. Roll back by disabling role policy and mobile capture first; retain accepted CRM activities/tasks and do not delete transactional customer data.
- Mobile signing keys remain outside Git. iOS archive/signing requires macOS/Xcode; public store distribution is a separate release decision.
