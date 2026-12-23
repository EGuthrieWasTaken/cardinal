# custom-widgets Specification

## Purpose

Lets an agent add a one-off interactive widget when no library widget fits, without giving that code any access to the app or the learner's data.

## Requirements

### Requirement: Add a custom widget
An agent SHALL be able to add a custom widget to a course through MCP. A custom widget has a name, its code, a parameter schema and a description of its readout values. Cards then reference it like a library widget.

#### Scenario: Agent adds a widget
- **WHEN** an agent adds a custom widget with code, schema and readout description
- **THEN** the widget is stored as a draft and `list_widgets` for that course includes it, marked custom

### Requirement: Sandbox
Custom widgets SHALL run in a sandboxed frame with no same-origin access, no network access and no storage. They SHALL exchange only parameters and readout values with the player, through messages.

#### Scenario: Network blocked
- **WHEN** a custom widget's code tries to fetch any URL
- **THEN** the request is blocked and the widget keeps running without it

#### Scenario: App data out of reach
- **WHEN** a custom widget's code tries to read the app's cookies, storage or parent page
- **THEN** the attempt fails

### Requirement: Validated and versioned like content
A custom widget SHALL pass the render walk-through before any card using it can be published: it renders, reports a readout and stays within its sandbox. Every change to a widget SHALL be stored as a revision with history and rollback, as for cards.

#### Scenario: Broken widget holds back its cards
- **WHEN** a custom widget throws on mount
- **THEN** cards that use it cannot be published, and validation names the widget

### Requirement: Promotion to the library
A custom widget SHALL be promotable into the widget library. Cards that used it SHALL keep working after promotion without being edited.

#### Scenario: Promoted widget keeps cards working
- **WHEN** a custom widget is promoted into the library
- **THEN** every card that referenced it renders with the library version and needs no edit
