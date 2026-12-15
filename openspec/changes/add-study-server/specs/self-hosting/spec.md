# Spec Delta

## Purpose

How cardinal runs: one self-contained service that hosts the player, the learner's data and, from M2, the MCP endpoint, either on a home server or on the learner's own computer.

## ADDED Requirements

### Requirement: One service, one data directory
Cardinal SHALL run as one service on one port. It serves the player, the app's HTTP API and, from M2, the MCP endpoint. It keeps all state (the database and exports) in one configurable data directory.

#### Scenario: Everything on one port
- **WHEN** cardinal starts with its default settings
- **THEN** the player, the API and the health check are all reachable on the configured port

### Requirement: Container image
The project SHALL publish a container image that runs the service with the data directory as a mounted volume.

#### Scenario: Data survives a restart
- **WHEN** the container is removed and started again with the same volume
- **THEN** all lessons, attempts and settings are still there

### Requirement: Local install
The project SHALL be installable as a command-line package that starts the same service on the learner's computer.

#### Scenario: Start locally
- **WHEN** the learner installs the package and runs `cardinal serve`
- **THEN** cardinal is reachable at a loopback address and prints that address

### Requirement: No accounts
Cardinal SHALL have no user accounts and no sign-up or login screens. Access control belongs to the deployment.

#### Scenario: Straight to the lessons
- **WHEN** the learner opens cardinal through an allowed route
- **THEN** the lesson home appears with no sign-in step in cardinal itself

### Requirement: Safe default binding
Cardinal SHALL listen only on the loopback interface unless an access mode is configured: a bearer token, or a trusted proxy whose authentication cardinal verifies. It SHALL refuse to start on any other interface without one.

#### Scenario: Exposed without access mode
- **WHEN** cardinal is configured to listen on all interfaces with no access mode
- **THEN** it does not start, and explains which settings would allow it

#### Scenario: Missing token
- **WHEN** token mode is on and a request arrives without the token
- **THEN** cardinal answers 401 and serves no content

#### Scenario: Unverified proxy request
- **WHEN** trusted-proxy mode is on and a request lacks a valid assertion from the proxy
- **THEN** cardinal answers 401

### Requirement: Health check
Cardinal SHALL expose a health endpoint that reports whether the database is reachable, without requiring access credentials and without revealing content.

#### Scenario: Healthy
- **WHEN** the health endpoint is requested while the database is reachable
- **THEN** it answers 200 with a status and the version only
