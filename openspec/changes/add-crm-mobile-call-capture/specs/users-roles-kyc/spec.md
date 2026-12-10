## ADDED Requirements

### Requirement: Dedicated Internal CRM Sales Role

The system SHALL expose CRM_SALES as an internal CRM role distinct from marketplace SELLER and buyer BUYER. A user with only BUYER or SELLER SHALL NOT gain CRM access. Granting or revoking CRM_SALES SHALL require a superuser, and the effective CRM role/scope SHALL be resolved server-side without treating BUYER or SELLER as CRM permissions.

#### Scenario: Superuser grants CRM sales access

- **WHEN** a superuser grants CRM_SALES to a site user
- **THEN** the role is shown as internal CRM sales in the user admin surface
- **AND** the user receives only assigned-row CRM access

#### Scenario: Marketplace seller is not CRM sales

- **WHEN** a user has only SELLER or BUYER
- **THEN** the CRM mobile policy, capture and restricted CRM endpoints deny access

#### Scenario: User has multiple roles

- **WHEN** a user has multiple roles including a CRM role and BUYER or SELLER
- **THEN** CRM access is derived from the effective CRM roles and admin-section policy
- **AND** BUYER/SELLER do not widen CRM scope

#### Scenario: Administrator revokes CRM sales

- **WHEN** a superuser removes the active CRM_SALES role
- **THEN** subsequent mobile sync and CRM API operations are denied
