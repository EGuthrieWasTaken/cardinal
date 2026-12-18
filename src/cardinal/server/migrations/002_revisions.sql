-- Every version of every card, newest last. A change is a new row; no row is ever changed or removed.
-- `content_json` is the card as it was then (its `status` included). `lesson_id`, `chapter_id` and
-- `position` say where it sat, so a deleted card can be put back where it was. A deleted card's last
-- revision has `deleted = 1`; its id stays reserved because its revisions stay.
CREATE TABLE card_revisions (
    course_id    TEXT NOT NULL,
    card_id      TEXT NOT NULL,
    rev          INTEGER NOT NULL,
    time         TEXT NOT NULL,
    client       TEXT NOT NULL,
    op           TEXT NOT NULL CHECK (op IN ('create', 'import', 'update', 'move', 'publish', 'delete', 'rollback', 'restore')),
    lesson_id    TEXT NOT NULL,
    chapter_id   TEXT NOT NULL,
    position     INTEGER NOT NULL,
    deleted      INTEGER NOT NULL DEFAULT 0 CHECK (deleted IN (0, 1)),
    status       TEXT NOT NULL,
    type         TEXT NOT NULL,
    quiz_only    INTEGER NOT NULL DEFAULT 0,
    fingerprint  TEXT NOT NULL,
    content_json TEXT NOT NULL,
    PRIMARY KEY (course_id, card_id, rev)
);

CREATE TRIGGER card_revisions_no_update BEFORE UPDATE ON card_revisions
BEGIN
    SELECT RAISE(ABORT, 'card revisions are append-only');
END;

CREATE TRIGGER card_revisions_no_delete BEFORE DELETE ON card_revisions
BEGIN
    SELECT RAISE(ABORT, 'card revisions are append-only');
END;

-- A card row is the working copy: its latest revision. `published_rev` is the newest revision that
-- was published, which is what learners see; it is NULL for a card nobody has published yet.
ALTER TABLE cards ADD COLUMN latest_rev INTEGER;
ALTER TABLE cards ADD COLUMN published_rev INTEGER;

-- The revision of the card that the learner was shown when answering.
ALTER TABLE attempts ADD COLUMN rev INTEGER;

-- Cards as learners see them: the last published revision, at the card's current place.
CREATE VIEW learner_cards AS
SELECT c.course_id AS course_id, c.id AS id, c.lesson_id AS lesson_id, c.chapter_id AS chapter_id,
       c.position AS position, r.type AS type, 'published' AS status, r.quiz_only AS quiz_only,
       r.fingerprint AS fingerprint, r.content_json AS data, r.rev AS rev
FROM cards c
JOIN card_revisions r ON r.course_id = c.course_id AND r.card_id = c.id AND r.rev = c.published_rev;

-- Cards from an M1 database start their history here.
INSERT INTO card_revisions (course_id, card_id, rev, time, client, op, lesson_id, chapter_id, position, deleted,
                            status, type, quiz_only, fingerprint, content_json)
SELECT c.course_id, c.id, 1, l.imported_at, 'migration', 'import', c.lesson_id, c.chapter_id, c.position, 0,
       c.status, c.type, c.quiz_only, c.fingerprint, c.data
FROM cards c
JOIN lessons l ON l.course_id = c.course_id AND l.id = c.lesson_id;

UPDATE cards SET latest_rev = 1, published_rev = CASE WHEN status = 'published' THEN 1 ELSE NULL END;

-- An M1 attempt gets revision 1 where its answer key still matches; otherwise no revision holds what was answered.
UPDATE attempts SET rev = (
    SELECT 1 FROM cards c
    WHERE c.course_id = attempts.course_id AND c.id = attempts.card_id
      AND c.published_rev IS NOT NULL AND c.fingerprint = attempts.fingerprint
);
