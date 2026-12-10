## ADDED Requirements

### Requirement: Administrator device security

The service SHALL record active web and mobile sessions with the device information, IP, and approximate location when IP geolocation is configured. An authorized admin SHALL be able to revoke individual sessions and all sessions for an authorized user. Only a superuser SHALL be allowed to revoke sessions site-wide.

#### Scenario: One device is revoked

- **GIVEN** an account is signed in on two devices
- **WHEN** an administrator revokes one device
- **THEN** its access and refresh credentials cannot be used again
- **AND** the other device retains its session
