-- The course map: one record per lecture, with its topics, the pages each topic is on and what the
-- instructor said about it. Replacing a lecture deletes its record, and its topics go with it.

CREATE TABLE course_lectures (
    course_id     TEXT NOT NULL REFERENCES courses(id),
    number        INTEGER NOT NULL,
    date          TEXT,
    notation_json TEXT NOT NULL DEFAULT '[]',
    recorded_at   TEXT NOT NULL,
    client        TEXT NOT NULL,
    PRIMARY KEY (course_id, number)
);

-- `title` is what this lecture calls the topic, so a later lecture never changes an earlier record.
CREATE TABLE lecture_topics (
    course_id TEXT NOT NULL,
    lecture   INTEGER NOT NULL,
    topic     TEXT NOT NULL,
    title     TEXT,
    position  INTEGER NOT NULL,
    PRIMARY KEY (course_id, lecture, topic),
    FOREIGN KEY (course_id, lecture) REFERENCES course_lectures(course_id, number) ON DELETE CASCADE
);

-- `page_json` is a page, slide or timestamp: a JSON number or string, as in a card's sources.
CREATE TABLE topic_sources (
    course_id TEXT NOT NULL,
    lecture   INTEGER NOT NULL,
    topic     TEXT NOT NULL,
    position  INTEGER NOT NULL,
    source_id INTEGER NOT NULL REFERENCES sources(id),
    page_json TEXT NOT NULL,
    PRIMARY KEY (course_id, lecture, topic, position),
    FOREIGN KEY (course_id, lecture, topic) REFERENCES lecture_topics(course_id, lecture, topic) ON DELETE CASCADE
);

CREATE TABLE topic_remarks (
    course_id TEXT NOT NULL,
    lecture   INTEGER NOT NULL,
    topic     TEXT NOT NULL,
    position  INTEGER NOT NULL,
    text      TEXT NOT NULL,
    source_id INTEGER NOT NULL REFERENCES sources(id),
    page_json TEXT NOT NULL,
    PRIMARY KEY (course_id, lecture, topic, position),
    FOREIGN KEY (course_id, lecture, topic) REFERENCES lecture_topics(course_id, lecture, topic) ON DELETE CASCADE
);
