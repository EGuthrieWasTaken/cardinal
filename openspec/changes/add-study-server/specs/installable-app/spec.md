# Spec Delta

## Purpose

Lets the learner install cardinal from the browser as an app on a laptop or a phone, with no app store, and keeps the installed app quick to open.

## ADDED Requirements

### Requirement: Web app manifest
The app SHALL serve a web app manifest with the name "Cardinal", regular and maskable icons, theme colors, a start page and standalone display, so that supporting browsers offer to install it.

#### Scenario: Desktop install
- **WHEN** the learner opens cardinal in a desktop Chromium-based browser
- **THEN** the browser offers to install it, and the installed app opens in its own window without browser controls

#### Scenario: Phone home screen
- **WHEN** the learner adds cardinal to a phone's home screen and opens it from there
- **THEN** it opens full screen without browser controls

### Requirement: Cached app shell
A service worker SHALL cache the app shell, meaning the player's code, styles, fonts and math renderer. The installed app then starts without fetching its own code. When the server cannot be reached, the app SHALL say so plainly instead of showing a browser error page.

#### Scenario: Server unreachable
- **WHEN** the installed app is opened while the server cannot be reached
- **THEN** the app shell loads and states that it cannot reach the cardinal server

### Requirement: Same-origin assets
The app SHALL load every script, style sheet, font and image from its own origin.

#### Scenario: No third-party requests
- **WHEN** a lesson is studied from start to finish
- **THEN** every request the app makes goes to the cardinal server's origin

### Requirement: Updates between sessions
When a new version is deployed, the installed app SHALL switch to it on its next launch, or when the learner accepts an update notice. It SHALL NOT swap code in the middle of a lesson, and the learner SHALL never need to clear caches.

#### Scenario: Update on next launch
- **WHEN** a new version is deployed while the app is closed
- **THEN** the next launch runs the new version

#### Scenario: No swap mid-lesson
- **WHEN** a new version is deployed while the learner is on a card
- **THEN** the current lesson keeps running the old version until the learner reloads or relaunches

### Requirement: Works behind an authenticating proxy
Installation, the manifest and the service worker SHALL work when cardinal sits behind a reverse proxy that authenticates requests with cookies. When the proxy's session has expired, the app SHALL tell the learner to sign in again.

#### Scenario: Expired proxy session
- **WHEN** the proxy's sign-in has expired and the app requests a lesson
- **THEN** the app shows a notice with a link that opens the proxy's sign-in page
