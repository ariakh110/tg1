## ADDED Requirements

### Requirement: Latest distinct recorded domestic price movement
The system SHALL display domestic market movement against the latest snapshot from a prior Tehran-local date whose normalized price differs from the current effective normalized price, rather than always comparing with the immediately prior date. The current day's snapshot SHALL NOT be used as prior history. The percentage SHALL be (current minus comparison price) divided by comparison price, multiplied by 100, rounded to two decimal places.

#### Scenario: Latest two recorded prices are equal but an older value differs
- **WHEN** the current normalized price equals the latest daily snapshot and an older snapshot has a different positive normalized price
- **THEN** the market row compares with the newest snapshot having a different value
- **AND** it shows that latest recorded movement instead of 0% from the immediately preceding day

#### Scenario: History contains only the current price
- **WHEN** at least one usable prior snapshot exists but no snapshot differs from the current normalized price
- **THEN** the market row shows 0% and an unchanged state

#### Scenario: No usable prior snapshot exists
- **WHEN** the product has no prior usable normalized price snapshot
- **THEN** the row is marked as new and no percentage is invented

### Requirement: In-row domestic price-history dialog
The system SHALL provide a chart action beside each domestic price-movement badge. The action SHALL open a centered modal for the same product and support 7-, 30- and 90-day daily history.

#### Scenario: Visitor opens the selected product chart
- **WHEN** the visitor activates the chart action in a product row
- **THEN** a centered dialog shows that product's real price history, latest movement and comparison date where available
- **AND** selecting a range requests and displays that range's data
- **AND** the dialog displays honest loading, error, empty and single-point states

#### Scenario: Visitor closes the chart
- **WHEN** the visitor closes the dialog with Escape, the close control or the backdrop
- **THEN** the modal closes and keyboard focus returns to the chart action that opened it

### Requirement: Persian tonne display for live steel offers
The system SHALL display official live-board offer and demand volumes in tonnes in desktop and mobile views, and SHALL translate known board states to Persian without changing stored source values.

#### Scenario: Source volume is expressed in thousand kilograms
- **WHEN** the source reports a volume unit of 1000 kilograms
- **THEN** the displayed value keeps the source number and uses the Persian tonne unit

#### Scenario: Source volume is expressed in kilograms
- **WHEN** the source reports a volume unit of kilograms
- **THEN** the displayed value is converted to tonnes by dividing by 1000

#### Scenario: Source board status is a known English value
- **WHEN** the source status is Matched, Unmatched or Registered
- **THEN** the board displays a Persian label in both desktop and mobile views

#### Scenario: Source status is unknown Latin text
- **WHEN** a status string is not recognized and contains Latin characters
- **THEN** the board displays a Persian unknown-status label
- **AND** a Persian source status remains unchanged
