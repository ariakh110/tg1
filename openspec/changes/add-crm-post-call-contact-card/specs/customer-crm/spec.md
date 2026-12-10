## ADDED Requirements

### Requirement: Explicit post-call contact-card destinations

The CRM SHALL offer a manually selected contact-card action after a successful call and from an authorized customer profile. The phone dialed SHALL remain distinct from the SMS and messenger destinations. An operator SHALL confirm the customer's request for the selected destinations before any card is sent.

#### Scenario: SMS on one line and WhatsApp on another

- **WHEN** an authorized operator confirms SMS to the first line and WhatsApp to the second line
- **THEN** the CRM queues SMS for the first line and prepares the WhatsApp draft for the second
- **AND** opening WhatsApp does not claim delivery

#### Scenario: A one-time number is used

- **WHEN** the operator enters a mobile number for this card only
- **THEN** it is saved as the delivery destination for this request
- **AND** the customer profile's stored numbers are unchanged

#### Scenario: The target number is associated with another customer

- **WHEN** a selected destination matches a different customer profile
- **THEN** the CRM prevents the request and reports the conflict without revealing the other profile

### Requirement: Channel-appropriate delivery and recording

The CRM SHALL show distinct delivery states for SMS, Telegram and a manually sent WhatsApp draft. A Telegram invite SHALL be scoped to one delivery of the public contact card and SHALL NOT verify a phone number or establish a permanent account binding.

#### Scenario: Telegram has no verified destination

- **WHEN** the customer chooses Telegram and the selected line has no verified chat binding
- **THEN** SMS contains a short-lived single-use invitation and Telegram remains pending
- **AND** pressing Start with a valid invitation requests the public card once

#### Scenario: A mobile request is retried

- **WHEN** the same confirmed call and card request are received again
- **THEN** the backend returns the existing result and does not enqueue a second delivery
