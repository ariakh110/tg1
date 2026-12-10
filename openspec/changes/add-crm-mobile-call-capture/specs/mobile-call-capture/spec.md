## ADDED Requirements

### Requirement: Role-Based Mobile Call Policy

A full administrator SHALL configure ASK or OFF per CRM role and choose the initial UI action REGISTER or DISCARD. The initial UI action SHALL never count as user consent. BUYER and SELLER policies SHALL remain OFF and uneditable. The server SHALL version each policy change.

#### Scenario: ASK permits a deliberate manual entry

- **WHEN** the effective CRM role policy is ASK and the user opens the call form
- **THEN** the app lets the user enter call details manually
- **AND** presents a separate in-app confirmation after the result form and before transmission

#### Scenario: Policy is off

- **WHEN** the effective CRM role policy is OFF
- **THEN** the app does not submit a mobile call capture
- **AND** no device call event or call history is read to create a capture

#### Scenario: Default action is not consent

- **WHEN** the confirmation screen opens with REGISTER as its configured initial focus
- **THEN** the app still requires an explicit user tap to register the result
- **AND** opening the form, focusing a button, or saving a local draft does not send call data

### Requirement: Manual Call Capture on Android and iOS

The companion SHALL provide the same user-opened manual call form on Android and iOS. It SHALL NOT become the default Phone/Dialer, read device call history or call state, integrate with Telecom, request Call Log or call-state permissions, or create a post-call system notification.

#### Scenario: Android manual entry

- **WHEN** an Android user chooses to record a call
- **THEN** the user enters the phone number, direction, call outcome, call time, and result manually
- **AND** the app does not request Phone/Dialer, Call Log, Telecom, or call-state access

#### Scenario: iOS manual entry

- **WHEN** an iOS user chooses to record a call
- **THEN** the user enters the call details manually
- **AND** the app does not read third-party cellular call history

#### Scenario: No call notification is generated

- **WHEN** a device call ends or goes unanswered
- **THEN** the companion does not detect that event or show a system notification
- **AND** a user may open the app later and start a manual entry

### Requirement: Explicit and Auditable Call Result

The app SHALL require an explicit REGISTER tap on the in-app confirmation screen and a non-empty user-written summary before submitting a capture. The capture SHALL include a stable event UUID, actor, effective CRM role, immutable policy revision accepted at consent time, manually entered call metadata, user-entered call time, and consent time. An optional next-action task and due time SHALL be created only when selected by the user.

#### Scenario: User confirms a call result

- **WHEN** the user writes a non-empty summary, reviews the call result, and explicitly taps REGISTER while the effective policy is ASK
- **THEN** the app records the consent time and submits the capture with the applicable policy revision
- **AND** the server records the consented call once

#### Scenario: User discards or leaves a draft

- **WHEN** the user explicitly taps DISCARD or leaves the form without confirming registration
- **THEN** no call event is sent to the server
- **AND** explicit DISCARD immediately removes the local draft

#### Scenario: Missed call is deliberately registered

- **WHEN** the user manually selects a missed or unanswered call outcome, writes a summary, and explicitly confirms registration
- **THEN** the selected outcome is recorded with the summary like any other consented call

#### Scenario: Replayed event

- **WHEN** the device retries the same event UUID after a network failure
- **THEN** the server returns the original result to its actor and creates no duplicate activity or task

### Requirement: Encrypted Offline Queue

A local draft and a consented call result waiting for server acknowledgement SHALL be stored only as encrypted, account-bound local data protected by the platform keystore. A call awaiting consent SHALL never be uploaded. An unsubmitted draft SHALL expire locally after seven days; a consented offline result SHALL remain queued for safe retry until acknowledged or explicitly removed under the account's data-retention controls.

#### Scenario: Offline after consent

- **WHEN** the user explicitly confirms a result without network access
- **THEN** the app retains authenticated ciphertext for the current site user and retries safely when online

#### Scenario: Account changes

- **WHEN** another site account logs in while a consented event remains queued
- **THEN** the event is not submitted under the new account

#### Scenario: Policy turns off after offline consent

- **WHEN** a result was explicitly consented under an ASK policy revision but the current policy later changes to OFF
- **THEN** the server may accept that already-consented retry only while the actor still has an active CRM role
- **AND** the user-entered call time cannot be used to bypass a policy that was OFF at consent time

#### Scenario: Unsubmitted draft expires

- **WHEN** a local draft remains unsubmitted for seven days
- **THEN** the app removes it locally without a server request

### Requirement: Manager Review of Unlinked Calls

A consented capture with a private or invalid phone number, or a number outside the actor's assigned customer scope, SHALL enter a manager review queue without revealing a customer match. An authorized manager or marketer SHALL link and assign it once or reject it with personal-data redaction.

#### Scenario: Out-of-scope phone

- **WHEN** a CRM_SALES user submits a call for a number belonging to an unassigned or differently assigned customer
- **THEN** the capture enters PENDING_REVIEW without a customer link
- **AND** the actor receives no match identifier, customer name, or existence detail

#### Scenario: Manager resolves capture

- **WHEN** an authorized reviewer links a pending capture and chooses an active CRM sales owner
- **THEN** the activity and optional task appear under the selected customer and owner exactly once

#### Scenario: Manager rejects capture

- **WHEN** an authorized reviewer confirms rejection
- **THEN** the phone, summary, and call metadata are redacted and only a minimal audit tombstone remains

#### Scenario: Unauthorized review

- **WHEN** CRM_SALES requests the manager review queue or attempts to resolve another user's pending capture
- **THEN** the API denies access without disclosing pending customer matches

### Requirement: Call Data Privacy

Call audio, device call history, and contact lists SHALL NOT be collected. Phone numbers, customer names, and result summaries SHALL NOT be exposed in application/server logs, traces, metrics, analytics, or system notifications.

#### Scenario: Diagnostics are emitted

- **WHEN** the app or API logs an error while processing a call
- **THEN** phone number, customer name, and result summary are omitted

#### Scenario: Operating system surfaces a notification

- **WHEN** the operating system displays a notification from the companion
- **THEN** it contains no call prompt or call-related personal data
