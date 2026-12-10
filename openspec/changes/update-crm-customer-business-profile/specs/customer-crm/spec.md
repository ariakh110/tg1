## ADDED Requirements

### Requirement: Complete customer intake

The CRM SHALL allow the operator to capture optional company, contact title, buying decision role, province, city, business sector, and customer notes when creating a customer. Mobile call capture SHALL offer the shared identity and business fields when capturing a new customer. The CRM SHALL preserve customer ownership and enforce existing customer scope on access.

#### Scenario: An operator adds a lead from the mobile customer list

- **WHEN** an authorized operator submits a valid name and mobile with optional profile details
- **THEN** the CRM stores a single record owned by that operator and allows authorized staff to view the same fields in the web profile
- **AND** completing the form does not create a call or send a message

#### Scenario: A call creates a new customer profile

- **WHEN** an authorized operator confirms a new call with province, city, and business sector
- **THEN** the CRM stores the fields on the linked customer
- **AND** replaying the call does not overwrite later profile edits
