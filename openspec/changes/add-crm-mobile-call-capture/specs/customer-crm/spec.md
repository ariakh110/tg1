## ADDED Requirements

### Requirement: CRM Customer Assignment

Each CRM customer SHALL have a nullable assigned internal CRM user. Existing customer records SHALL remain unassigned until an authorized administrator or marketer explicitly assigns them. Reassignment SHALL preserve existing activities, tasks, opportunities, and customer history.

#### Scenario: Manager assigns a legacy customer

- **WHEN** an authorized manager assigns an unassigned customer to an active CRM_SALES user
- **THEN** the customer and permitted linked CRM work become visible to that user
- **AND** the assignment actor and time are auditable

#### Scenario: Sales role cannot set ownership

- **WHEN** a CRM_SALES user attempts to assign a customer to self or another user
- **THEN** the API denies the action without changing the customer

### Requirement: Assigned-Only CRM Access

CRM_SALES API responses and operations SHALL be limited to customers assigned to the current user and that user's permitted work linked to those customers. The same scope SHALL apply to list, search, phone lookup, detail, balance, transaction history, nested serialization, aggregate, funnel, and every object action. CRM_SALES SHALL receive balance and transaction history for assigned customers as read-only data. CRM_SALES SHALL NOT receive finance data for other customers or perform financial mutations.

#### Scenario: Assigned customer lookup

- **WHEN** a CRM_SALES user searches an assigned customer's phone or name
- **THEN** only the assigned customer and permitted CRM fields are returned

#### Scenario: Unassigned customer lookup

- **WHEN** a CRM_SALES user searches by the phone of an unassigned or another user's customer
- **THEN** the API returns a neutral unavailable result without disclosing whether a match exists

#### Scenario: Direct object access

- **WHEN** a CRM_SALES user requests detail, update, complete, or delete for another user's customer or work item
- **THEN** the API returns an unavailable/denied response and does not reveal or change the object

#### Scenario: Customer finance fields

- **WHEN** CRM_SALES reads an assigned customer
- **THEN** the response includes the customer's balance and transaction history as read-only data

#### Scenario: Finance lookup for another customer

- **WHEN** CRM_SALES requests balance or a transaction linked to an unassigned customer or another salesperson's customer
- **THEN** the API returns a neutral unavailable/denied response without disclosing the customer or transaction

#### Scenario: CRM sales attempts a financial mutation

- **WHEN** CRM_SALES attempts to create, update, delete, refund, or record a payment/transaction
- **THEN** the API denies the operation without changing financial data

### Requirement: Mobile Call CRM Projection

A consented mobile call associated with an accessible customer SHALL be represented in the existing customer activity timeline. An optional next action SHALL create one task owned by the capturing user and linked to that customer. Mobile capture SHALL NOT create or mutate orders, payments, or external messages.

#### Scenario: Call and next action save atomically

- **WHEN** the user saves a consented call with a valid summary and optional follow-up
- **THEN** one call activity and at most one owned task are committed together
- **AND** a repeated event UUID returns the prior result without creating another activity or task

#### Scenario: Valid new caller becomes assigned lead

- **WHEN** a CRM_SALES user saves a consented call for a globally new valid Iranian mobile
- **THEN** one customer is created with the phone as initial name and assigned to the capturing user
- **AND** the source is recorded as mobile call intake

#### Scenario: Existing customer data is preserved

- **WHEN** a phone belongs to an existing customer
- **THEN** the existing customer is not overwritten or duplicated
- **AND** a CRM_SALES caller may link only if the customer is assigned to that caller
