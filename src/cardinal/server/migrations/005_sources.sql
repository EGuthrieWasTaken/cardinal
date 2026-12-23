-- Course settings and the register of a course's source files. Cardinal never opens a source file:
-- `location` is whatever string the agent can resolve (a path in its file store, a URL).

-- NULL means the default (see `courses` in the server package); a NULL lecture count is not known.
ALTER TABLE courses ADD COLUMN naming_scheme TEXT;
ALTER TABLE courses ADD COLUMN expected_kinds_json TEXT;
ALTER TABLE courses ADD COLUMN lecture_count INTEGER;
-- Lessons carry their course's acronym list themselves; this one is for a course that has no lesson yet.
ALTER TABLE courses ADD COLUMN acronyms_json TEXT NOT NULL DEFAULT '[]';

-- One row per file, known by its hash. `exam_marked` is set when the instructor said it is exam material.
-- `priority` is NULL until an agent sets one; the default for the file's kind applies then.
CREATE TABLE sources (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    course_id     TEXT NOT NULL REFERENCES courses(id),
    location      TEXT NOT NULL,
    sha256        TEXT NOT NULL,
    kind          TEXT NOT NULL,
    lecture       INTEGER,
    date          TEXT,
    title         TEXT,
    exam_marked   INTEGER NOT NULL DEFAULT 0 CHECK (exam_marked IN (0, 1)),
    priority      INTEGER,
    registered_at TEXT NOT NULL,
    client        TEXT NOT NULL,
    UNIQUE (course_id, sha256),
    UNIQUE (course_id, location)
);

-- Where a file used to be, so a card that cites its old location still points at it after a move.
CREATE TABLE source_past_locations (
    course_id TEXT NOT NULL,
    location  TEXT NOT NULL,
    source_id INTEGER NOT NULL REFERENCES sources(id),
    moved_at  TEXT NOT NULL,
    PRIMARY KEY (course_id, location, source_id)
);
