## ADDED Requirements

### Requirement: Independent contact-card destinations

The CRM SHALL offer a manually selected contact-card action after a successful call and from an authorized customer profile. The operator SHALL be able to select any combination of SMS, Bale, Rubika, WhatsApp, and Telegram, optionally enter message text, and confirm the customer's request for the selected destinations. Each selected channel SHALL have its own destination. The dialed number SHALL remain distinct from delivery destinations.

#### Scenario: Another channel follows SMS

- **GIVEN** a card request already used SMS
- **WHEN** the operator confirms a new request with Bale and WhatsApp selected
- **THEN** the CRM records the two selected destinations without sending SMS
- **AND** opening a chat or copying text does not claim delivery

#### Scenario: An alternate destination is used

- **WHEN** the operator enters a one-time destination
- **THEN** the destination applies only to the current request
- **AND** if the number belongs to another customer, the request is blocked without revealing that profile

### Requirement: Marketer CRM ownership

An admin SHALL be able to activate a marketer role and manually assign customers. A marketer SHALL be able to register leads and see only their own eligible CRM work and customer records. A marketer SHALL NOT read or mutate another operator's customer before assignment by an admin.

#### Scenario: A customer is reassigned to the marketer

- **WHEN** the marketer tries to read another operator's customer
- **THEN** the CRM returns no record
- **WHEN** an administrator assigns that customer to the marketer
- **THEN** the customer appears in the marketer's workspace
