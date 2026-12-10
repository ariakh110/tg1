## Context

The existing CRM has unique normalized customer phones, inbound activities, standalone work tasks, opportunities and a unified work queue. The operator works alone; task scheduling is internal, outbound SMS/Bale remains manual.

## Goals / Non-Goals

- Goals: capture one call in one submit, avoid duplicate callers and duplicate retries, leave an actionable queue item, and keep existing customer/order data safe.
- Non-Goals: telephony integration, automatic customer messaging, transaction/order creation or a new CRM data model.

## Decisions

- Decision: expose a CRM-admin-only `POST /crm/phone-intake/` endpoint and make the full write transactional.
- Decision: use `Customer.phone` for exact normalized lookup, `CustomerActivity` for the call, and `CrmTask` for next action.
- Decision: use the request UUID as the task idempotency key; a repeated request returns the task created by the first request.
- Decision: optional existing opportunity must belong to the same customer. A new topic creates a manual `CrmOpportunity` and its initial transition history.
- Decision: leave due time optional. Do not invent an SLA or send outbound messages.
- Decision: an incoming-call activity in the same transaction is evidence that the initial contact happened; the existing new-customer automation should not add its generic initial-contact task on top of the explicit next action.
- Decision: reuse current frontend palette and form components, with a collapsed CTA, exact phone lookup, a read-only matched-customer summary, and mobile one-column layout.

## Risks / Trade-offs

- Search is eventually followed by a server-side exact match; the API remains authoritative if another operator writes the same phone concurrently.
- The CRM can reference a site order only through its existing opportunity projection; this form never manufactures a transactional order or changes source status.
- A task without a date remains in the existing unscheduled bucket.

## Migration Plan

No migration. Rollback is code-only; captured CRM records remain valid activity/task/opportunity rows.

## Open Questions

None for this scoped single-operator flow.
