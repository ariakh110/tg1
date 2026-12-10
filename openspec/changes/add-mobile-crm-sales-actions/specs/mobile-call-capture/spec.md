## MODIFIED Requirements

### Requirement: Manual Call Capture on Android and iOS

The companion SHALL keep a user-opened call form on Android and iOS and SHALL NOT become the default Phone/Dialer or monitor call events in the background. Android MAY request `READ_CALL_LOG` only after the user taps the recent-call picker; it SHALL show no more than the latest 50 entries and SHALL copy only the user's selected entry into the existing local draft. The existing separate in-app confirmation remains required before CRM submission. iOS SHALL retain manual phone entry.

#### Scenario: Android user selects a recent call

- **WHEN** the user taps the recent-call picker and grants Android call-log access
- **THEN** the app displays at most 50 recent number-bearing calls and lets the user choose one
- **AND** it fills the draft with that row's number, time, direction, outcome, and duration
- **AND** no other call row is sent, stored, or read later in the background

#### Scenario: Android permission is denied or unavailable

- **WHEN** Android denies or cannot grant call-log access
- **THEN** the app explains the limitation and keeps manual number entry usable
- **AND** it does not retry in the background or switch to default-dialer behavior

#### Scenario: iOS user records a call

- **WHEN** an iOS user opens the call form
- **THEN** the app provides manual number entry without reading cellular call history

#### Scenario: User submits selected call metadata

- **WHEN** the user edits/reviews the selected call and explicitly confirms CRM registration under an enabled ASK policy
- **THEN** only that call's metadata is submitted with source `CALL_LOG`
- **AND** repeated event UUIDs remain idempotent
