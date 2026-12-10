# Change: Add quick CRM phone intake

## Why

The CRM operator currently records a phone caller through separate customer, activity, and task surfaces. That adds repeated entry and can leave a call without a traceable next action.

## What Changes

- Add one quick-capture form to the sales work queue.
- Add an atomic, idempotent API that matches or creates the customer, records the inbound call, optionally links/creates an opportunity, and creates the next-action task.
- Keep external messages manual and keep direct order mutations in the sales domain.

## Impact

- Affected specs: `customer-crm`.
- Affected code: `customers/views.py`, `customers/urls.py`, `customers/automation.py`, `app/lib/crmApi.js`, `app/components/admin/CrmWorkQueuePanel.js`.
- No database schema or migration change.
