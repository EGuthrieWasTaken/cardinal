# content-history Specification

## Purpose

Makes every content change reversible, and keeps a readable copy of all content outside the database as a backup and a source of diffs.

## Requirements

### Requirement: Revisions
Every change to a card SHALL be stored as a new revision, with the time and the client that made it. Changes include creating, updating, moving, deleting, restoring and changing status.

#### Scenario: Edit recorded
- **WHEN** an agent updates a card's explanation
- **THEN** a new revision is stored with the time, the client name and the new content, and the previous revision is unchanged

### Requirement: Card history
`get_card_history` SHALL return a card's revisions, newest first, each with its time, client and a diff from the revision before it.

#### Scenario: See what changed
- **WHEN** an agent requests the history of a card edited three times
- **THEN** it receives four revisions and a diff for each of the three edits

### Requirement: Rollback
`rollback_card` SHALL restore a card to an earlier revision by writing that content as a new revision, never by deleting history. A deleted card SHALL be restorable the same way.

#### Scenario: Undo an edit
- **WHEN** an agent rolls a card back to the revision before its last edit
- **THEN** the card's content matches that revision and the history shows the rollback as a new revision

#### Scenario: Restore a deleted card
- **WHEN** an agent rolls back a deleted card to its last revision before deletion
- **THEN** the card is back in its lesson with its id, and its attempts count again

### Requirement: Learners see the last published revision
The player and the study API SHALL serve each card's latest published revision. A card with changes that are not published SHALL show as it was last published, and a card that was never published SHALL stay hidden and SHALL NOT count toward progress.

#### Scenario: Pending edit not shown
- **WHEN** a published card has a newer revision that is a draft, because the edit has not been published or was held back by validation
- **THEN** the player shows the card as it was last published, and it counts toward progress as before

#### Scenario: Published edit shown
- **WHEN** the held-back edit is fixed and published
- **THEN** the learner sees the new content the next time the card is shown

### Requirement: Ids never reused
The id of a deleted card SHALL stay reserved in its course.

#### Scenario: Reusing a deleted id
- **WHEN** an agent creates a card with the id of a deleted card
- **THEN** the call fails and suggests restoring the deleted card instead

### Requirement: Scheduled JSON export
The server SHALL export all content nightly, and on demand, as lesson JSON documents in the interchange format, written to a configured directory. When that directory is a git working tree, the server SHALL commit the export if anything changed.

#### Scenario: Nothing changed
- **WHEN** the nightly export runs and no content changed since the last one
- **THEN** no file changes and no commit is made

#### Scenario: Content changed
- **WHEN** the nightly export runs after cards were edited
- **THEN** the changed lesson files are rewritten and one commit records them with a summary of the changes

### Requirement: Import
The server SHALL import lesson JSON documents, from M0 files or an export, creating revisions only for cards whose content differs and leaving the others untouched.

#### Scenario: Re-import an export
- **WHEN** the latest export is imported again
- **THEN** no new revisions are created
