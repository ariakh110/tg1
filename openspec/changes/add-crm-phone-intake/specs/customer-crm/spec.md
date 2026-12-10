## ADDED Requirements

### Requirement: Quick Inbound Call Capture
The CRM SHALL let an authorized operator capture an inbound call from the sales work queue in one form. The CRM SHALL match the normalized phone to an existing customer or require a name before creating a new customer with the incoming-call source. A successful capture SHALL append an inbound call activity and create the operator's stated next-action task. Existing customer fields SHALL remain unchanged. The task due time MAY be empty; the CRM SHALL NOT invent an SLA.

#### Scenario: Existing caller
- **WHEN** the operator submits a valid phone that matches a CRM customer with a call summary and next action
- **THEN** the activity and task link to that customer
- **AND** the customer's existing name, company, source and stage remain unchanged

#### Scenario: New caller
- **WHEN** the operator submits a valid unmatched phone with a name and next action
- **THEN** the CRM creates a customer with source `incoming_call`, an inbound call activity and the next-action task

#### Scenario: No due time
- **WHEN** the operator leaves the task due time empty
- **THEN** the task remains open in the existing unscheduled work-queue bucket

### Requirement: Atomic and Idempotent Call Capture
The CRM SHALL persist the customer, call activity, optional opportunity and next-action task as one transaction. Each capture SHALL require a request UUID; repeating the same UUID SHALL return the prior task without creating another customer, activity, opportunity or task. Invalid input or cross-customer opportunity links SHALL leave no partial capture.

#### Scenario: Retry after response loss
- **WHEN** the same valid capture request UUID is submitted more than once
- **THEN** the same task and customer are returned
- **AND** only one call activity and optional opportunity exist for that request

#### Scenario: Invalid opportunity link
- **WHEN** a request links an opportunity owned by another customer
- **THEN** the API rejects the capture and creates no activity or task

### Requirement: Link Call Work to Sales Need
The CRM SHALL let the operator link the next-action task to an existing opportunity owned by the matched customer or create a new manual opportunity from a topic. A CRM phone capture SHALL NOT create a transactional order, change an existing direct order's status/payment/amount, or send a customer message.

#### Scenario: Existing site order opportunity
- **WHEN** the operator links a customer task to that customer's existing opportunity projected from a direct site order
- **THEN** the task references the opportunity and remains visible in the CRM queue
- **AND** the direct order's transactional fields remain unchanged

#### Scenario: New sales topic
- **WHEN** the operator supplies a new topic instead of selecting an existing opportunity
- **THEN** the CRM creates a manual open opportunity and associates it with the customer and next-action task

#### Scenario: External contact remains manual
- **WHEN** a call is captured with an SMS/Bale follow-up title
- **THEN** the CRM creates only internal work and sends no external message
