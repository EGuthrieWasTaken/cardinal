# Spec Delta

## Purpose

A library of reusable interactive widgets (the "pokeable systems" on try-it and concept cards) that cards configure with JSON parameters instead of carrying their own code.

## ADDED Requirements

### Requirement: Widget catalog
The library SHALL provide at least these widgets, the first catalog, drawn from the statistics prototype (the widget contract itself assumes no subject, and other subjects add widgets): a distribution explorer, density versus mass, regression with draggable points (leverage and influence), extra sums of squares bars, ANOVA group means, a logistic curve, and a grouping picture for conditioning. It SHALL also include every other widget the four imported finals lessons use.

#### Scenario: Every catalog widget renders
- **WHEN** each catalog widget is mounted with its default parameters
- **THEN** it renders without errors and shows its readout

#### Scenario: Imported lessons need no missing widget
- **WHEN** the four finals lessons are imported
- **THEN** every widget they reference exists in the library

### Requirement: Parameter schema
Each widget SHALL publish a schema for its parameters. A card whose widget parameters do not match the schema SHALL be rejected, with an error that names the parameter.

#### Scenario: Bad parameter rejected
- **WHEN** a card sets the distribution explorer's `family` parameter to an unknown family
- **THEN** the card is rejected and the error names `family` and lists the allowed values

### Requirement: Readout
Each widget SHALL report its current state as named values, its readout, whenever the state changes. Try-it targets are checked against these values.

#### Scenario: Readout follows interaction
- **WHEN** the learner drags a point in the regression widget
- **THEN** the widget reports updated values for that point's leverage and the fitted slope

### Requirement: Pointer, touch and keyboard
Every widget SHALL work with a mouse, touch and the keyboard. Sliders SHALL be focusable, and a draggable point SHALL move with the arrow keys once focused.

#### Scenario: Keyboard drag
- **WHEN** the learner focuses a draggable point and presses the up arrow key
- **THEN** the point moves up one step and the readout updates

### Requirement: Self-contained widgets
Library widgets SHALL load nothing from other origins and SHALL keep no state beyond their own readout.

#### Scenario: No outside requests
- **WHEN** a lesson that uses every catalog widget is studied
- **THEN** no widget makes a network request to another origin
