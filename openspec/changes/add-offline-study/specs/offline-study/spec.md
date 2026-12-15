# Spec Delta

## Purpose

Lets the installed app keep working without a connection. Published lessons stay readable, and the learner's answers reach the server once it is reachable again.

## ADDED Requirements

### Requirement: Lessons available offline
The installed app SHALL keep on the device the published content of the lessons opened most recently (the last five by default) and of every lesson the learner pins, and SHALL open them with no connection.

#### Scenario: Study in airplane mode
- **WHEN** the device is offline and the learner opens a lesson they studied yesterday
- **THEN** the lesson opens at its last known position and its cards render and grade

#### Scenario: Lesson not on the device
- **WHEN** the device is offline and the learner opens a lesson that is neither recent nor pinned
- **THEN** the app says the lesson is not available offline

### Requirement: Queued actions
Answers, resets and resume positions made offline SHALL be stored on the device and sent to the server in the order they happened once it is reachable. Sending SHALL be idempotent, so a retry never records an attempt twice.

#### Scenario: Sync after reconnecting
- **WHEN** the learner answers fifteen cards offline and the device reconnects
- **THEN** the server records fifteen attempts with their original times, and the queue empties

#### Scenario: Interrupted sync
- **WHEN** the connection drops partway through sending the queue and later returns
- **THEN** each queued answer is recorded on the server exactly once

### Requirement: Offline indicators
While offline, or while unsent actions remain, the app SHALL show a small offline marker and the number of unsent answers in the Contents drawer and on the lesson home. It SHALL add no control to the card screen.

#### Scenario: Unsent answers shown
- **WHEN** eight answers are waiting to be sent
- **THEN** the drawer and the lesson home show eight unsent answers, and the card screen is unchanged

### Requirement: Offline answers against changed cards
An answer given offline to an older revision of a card SHALL be recorded under that revision. The card's progress then follows the stale-answer rule of `progress-tracking`.

#### Scenario: Card fixed while offline
- **WHEN** an agent corrects a card's answer key while the learner answers the old version offline
- **THEN** after sync the attempt is stored under the old revision, and the card shows as needing a new answer

### Requirement: Storage safety
The app SHALL ask the browser to keep its storage persistent. When persistence is refused and unsent answers exist, it SHALL warn the learner that those answers could be lost if the device clears storage.

#### Scenario: Persistence refused
- **WHEN** the browser refuses persistent storage and answers are waiting to be sent
- **THEN** the drawer shows a warning that the answers could be lost until the device reconnects
