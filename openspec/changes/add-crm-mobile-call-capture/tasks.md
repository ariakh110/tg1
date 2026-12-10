## 1. CRM role and row ownership

- [ ] 1.1 Add CRM_SALES role, Persian admin label, and superuser-only grant/revoke; keep it separate from marketplace SELLER.
- [ ] 1.2 Add nullable Customer.assigned_to and assignment audit/history without backfilling legacy customers.
- [ ] 1.3 Add server-side effective CRM scope and assigned-customer filtering to every customer, activity, follow-up, task, opportunity, search, aggregate, lookup, financial read, serializer, and object action.
- [ ] 1.4 Allow read-only balance/transaction history for assigned customers; deny financial writes/refunds/payments and messaging, assistant, campaign, automation, and full-admin routes to CRM_SALES.
- [ ] 1.5 Add the manager web control to assign/reassign customers to active CRM_SALES users.

## 2. Policy, capture, and review APIs

- [ ] 2.1 Add role-based ASK/OFF policy, default UI action and append-only revision history; lock BUYER/SELLER to OFF.
- [ ] 2.2 Add CrmMobileCallCapture with UUID idempotency, explicit consent evidence, call metadata and neutral resolution status.
- [ ] 2.3 Implement atomic capture: accessible customer match or safe new-lead creation, CustomerActivity, optional owned CrmTask, and neutral PENDING_REVIEW handling.
- [ ] 2.4 Add manager review actions to link/assign or reject and redact; keep actor/object access checks on every action.
- [ ] 2.5 Add authentication, customer/finance scope, denied finance mutations, idempotency, redaction, consent-time policy revision, and failure cases to backend automated tests.

## 3. Web administration

- [ ] 3.1 Add CRM_SALES to the superadmin-locked user role controls with a distinct Persian label.
- [ ] 3.2 Add policy settings per CRM role with the initial ASK/DISCARD behavior and clear copy that default focus is not consent.
- [ ] 3.3 Add pending mobile-call review list, customer link, salesperson assignment, and confirmed reject/redact action.
- [ ] 3.4 Add assignment state and filters for assigned/unassigned customers to the CRM web workspace.
- [ ] 3.5 Expose CRM_SALES balance and transaction history read-only on assigned customer details; hide payment/add/edit/delete controls for this role.

## 4. Flutter companion

- [ ] 4.1 Create the standalone Flutter project at `C:\Users\aria\Documents\DEV\platform\kavehmetal mobile` with Persian RTL, JWT login, effective-role guard, current policy, assigned customers/tasks, and read-only financial details for those customers.
- [ ] 4.2 Implement manual call entry and result form with required summary and optional task/due time on Android and iOS.
- [ ] 4.3 Implement encrypted, account-bound local drafts/consented queue, explicit discard, seven-day unsubmitted-draft expiry, retry, and idempotency acknowledgement.
- [ ] 4.4 Implement the shared manual entry and separate consent confirmation on Android and iOS; request no phone role, Telecom, Call Log, or call-state permissions.
- [ ] 4.5 Add Flutter/backend coverage for role/policy/consent states, customer financial read-only scope, denied writes, local expiry and Android/iOS manual flow; include no-call-permission checks.

## 5. Delivery and release

- [ ] 5.1 Add focused migrations, API documentation and deployment/backfill notes; preserve all legacy customers as unassigned.
- [ ] 5.2 Run backend security/data-scope tests, Flutter unit/widget tests and Android/iOS build verification; record exact commands and results.
- [ ] 5.3 Produce signed Android package and iOS archive only with owner-provided signing assets and an approved distribution target.
- [ ] 5.4 Update HANDOFF with deployment ordering, manual-only call entry, read-only financial scope, API endpoints, review procedure and release status.
