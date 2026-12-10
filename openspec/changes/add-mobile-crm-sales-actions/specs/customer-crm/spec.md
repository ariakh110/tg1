## ADDED Requirements

### Requirement: Personal CRM customer shortlist

The mobile CRM SHALL let each authenticated CRM user mark an accessible customer as a personal favorite and filter the customer list to that user's favorites. Favorite state and optional messenger links SHALL be private to that user and customer. Every read/write SHALL apply the user's existing CRM customer scope.

#### Scenario: Salesperson favorites an assigned customer

- **WHEN** a CRM_SALES user marks an assigned customer as a favorite
- **THEN** that customer appears in the user's favorites filter
- **AND** the preference does not alter other users' views or customer assignment

#### Scenario: Salesperson tries to favorite another user's customer

- **WHEN** a CRM_SALES user updates a preference for an unassigned customer
- **THEN** the API returns an unavailable response and changes nothing

### Requirement: Mobile contact actions and marketing activity

The mobile customer profile SHALL offer phone-number actions and external messenger links, plus a way to record a marketing interaction in the CRM activity timeline. A user-selected follow-up time SHALL create one pending follow-up owned by that CRM user. The app SHALL NOT send external messages or files.

#### Scenario: Record a marketing touch

- **WHEN** an authenticated CRM user records the channel, result, and summary for an accessible customer
- **THEN** one correctly channel-tagged activity is added to that customer's timeline
- **AND** retrying the same event UUID does not create a duplicate activity

#### Scenario: Schedule a next step

- **WHEN** the user adds a follow-up time while recording the interaction
- **THEN** one pending follow-up linked to the activity is owned by that user

#### Scenario: Open a customer communication channel

- **WHEN** the user taps call or a messenger action on an accessible customer's profile
- **THEN** the OS opens the phone dialer or selected external conversation link
- **AND** the user controls the call, message, and file sending

#### Scenario: Read-only finance is unchanged

- **WHEN** CRM_SALES uses a contact action or logs a marketing activity
- **THEN** no financial record is created or modified
