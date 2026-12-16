-- Lessons, as imported from lesson JSON. A card is stored as its canonical JSON so that
-- exporting a lesson reproduces the imported file byte for byte.
CREATE TABLE courses (
    id    TEXT PRIMARY KEY,
    code  TEXT,
    title TEXT NOT NULL
);

CREATE TABLE lessons (
    course_id      TEXT NOT NULL REFERENCES courses(id),
    id             TEXT NOT NULL,
    title          TEXT NOT NULL,
    position       INTEGER NOT NULL,
    schema_version INTEGER NOT NULL,
    course_json    TEXT NOT NULL,
    imported_at    TEXT NOT NULL,
    PRIMARY KEY (course_id, id)
);

CREATE TABLE chapters (
    course_id TEXT NOT NULL,
    lesson_id TEXT NOT NULL,
    id        TEXT NOT NULL,
    title     TEXT NOT NULL,
    position  INTEGER NOT NULL,
    PRIMARY KEY (course_id, lesson_id, id),
    FOREIGN KEY (course_id, lesson_id) REFERENCES lessons(course_id, id) ON DELETE CASCADE
);

-- Card ids are unique within a course, so a card keeps its identity (and its progress)
-- when it moves between chapters or lessons.
CREATE TABLE cards (
    course_id   TEXT NOT NULL,
    id          TEXT NOT NULL,
    lesson_id   TEXT NOT NULL,
    chapter_id  TEXT NOT NULL,
    position    INTEGER NOT NULL,
    type        TEXT NOT NULL,
    status      TEXT NOT NULL,
    quiz_only   INTEGER NOT NULL DEFAULT 0,
    fingerprint TEXT NOT NULL,
    data        TEXT NOT NULL,
    PRIMARY KEY (course_id, id),
    FOREIGN KEY (course_id, lesson_id) REFERENCES lessons(course_id, id) ON DELETE CASCADE
);
CREATE INDEX cards_by_lesson ON cards (course_id, lesson_id, chapter_id, position);

-- Every answer ever given. Never edited or deleted: resets only hide them.
CREATE TABLE attempts (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    course_id     TEXT NOT NULL,
    lesson_id     TEXT NOT NULL,
    card_id       TEXT NOT NULL,
    fingerprint   TEXT NOT NULL,
    mode          TEXT NOT NULL CHECK (mode IN ('lesson', 'quiz')),
    answer_index  INTEGER,
    answer_number REAL,
    answer_raw    TEXT,
    correct       INTEGER NOT NULL CHECK (correct IN (0, 1)),
    misconception TEXT,
    device_id     TEXT,
    device_label  TEXT,
    source        TEXT NOT NULL DEFAULT 'player',
    at            TEXT NOT NULL
);
CREATE INDEX attempts_by_card ON attempts (course_id, card_id, mode, at);
CREATE INDEX attempts_by_lesson ON attempts (course_id, lesson_id, at);

-- A reset hides the answers (and "seen" marks) of the cards it names, as of its time.
CREATE TABLE resets (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    course_id TEXT NOT NULL,
    lesson_id TEXT NOT NULL,
    scope     TEXT NOT NULL CHECK (scope IN ('chapter', 'lesson')),
    chapter_id TEXT,
    device_id TEXT,
    at        TEXT NOT NULL
);

CREATE TABLE reset_cards (
    reset_id  INTEGER NOT NULL REFERENCES resets(id),
    course_id TEXT NOT NULL,
    card_id   TEXT NOT NULL,
    at        TEXT NOT NULL,
    PRIMARY KEY (reset_id, card_id)
);
CREATE INDEX reset_cards_by_card ON reset_cards (course_id, card_id, at);

CREATE TABLE seen (
    course_id TEXT NOT NULL,
    card_id   TEXT NOT NULL,
    lesson_id TEXT NOT NULL,
    at        TEXT NOT NULL,
    PRIMARY KEY (course_id, card_id)
);

-- Per-lesson state: where to resume, and when the end-of-lesson quiz was finished.
CREATE TABLE lesson_state (
    course_id      TEXT NOT NULL,
    lesson_id      TEXT NOT NULL,
    position       TEXT,
    position_at    TEXT,
    quiz_done_at   TEXT,
    reset_at       TEXT,
    PRIMARY KEY (course_id, lesson_id)
);
