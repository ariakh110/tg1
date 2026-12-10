## ADDED Requirements

### Requirement: Published trailer inventory

The showroom SHALL display only administrator-published units. Buyers SHALL be able to filter by trailer type and condition and view the supplied technical and delivery information.

#### Scenario: An administrator drafts an inventory record

- **WHEN** a record exists with its published flag off
- **THEN** it SHALL NOT be included in the public inventory response

### Requirement: Cargo-led trailer inquiry

The showroom SHALL distinguish flatbed, coil and container use cases. Buyers SHALL be able to request a quote for a selected type or published model through the existing verified CRM inquiry flow using whole units.

#### Scenario: A buyer selects a published trailer

- **WHEN** the buyer starts a quote from a published inventory card
- **THEN** the inquiry SHALL be prefilled with the trailer name and inventory reference
