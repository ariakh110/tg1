## 1. Backend capture flow

- [x] 1.1 Add explicit input validation for normalized Iranian phone, new-customer name, next action, optional deadline, request UUID, and optional opportunity/topic.
- [x] 1.2 Add CRM-admin-only atomic endpoint; reuse existing customer, create inbound activity, optional manual opportunity/history, and one idempotent task.
- [x] 1.3 Prevent customer-created and opportunity-created automations from adding generic tasks on top of an explicit phone-intake action.
- [x] 1.4 Add the endpoint URL and response with customer, activity, opportunity, task, and replay state.

## 2. Work-queue capture UX

- [x] 2.1 Add the API client method with stable request UUID across retries.
- [x] 2.2 Add a collapsible RTL form with debounced exact-phone matching, existing opportunity linking, optional new topic, optional due time, loading/error/success states, and keyboard labels.
- [x] 2.3 Reload the queue after a successful capture and preserve values on an error.

## 3. Delivery records

- [x] 3.1 Add the OpenSpec proposal/design/delta and verify each requirement has scenarios.
- [x] 3.2 Run Python compile/Django system check, migration consistency, changed-file ESLint, OpenSpec structure review, and `git diff --check`; record actual results. Strict CLI validation was unavailable because the CLI is not installed.
- [x] 3.3 Update the feature handoff with files, checks, limitations, and that no deployment occurred.
