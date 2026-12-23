-- Notation: how a concept is written, and which forms to avoid. `scope` is a course id, or `default` for the
-- learner's own notation, which applies where a course's sheet has no entry for the concept. No course can
-- be called `default`. A course's entry says where the instructor's form is from.

CREATE TABLE notation (
    scope      TEXT NOT NULL,
    concept    TEXT NOT NULL,
    preferred  TEXT NOT NULL,
    avoid_json TEXT NOT NULL DEFAULT '[]',
    note       TEXT,
    source_id  INTEGER REFERENCES sources(id),
    page_json  TEXT,
    updated_at TEXT NOT NULL,
    client     TEXT NOT NULL,
    PRIMARY KEY (scope, concept)
);

INSERT INTO notation (scope, concept, preferred, avoid_json, note, updated_at, client) VALUES
    ('default', 'matrix', 'X', '[]',
     'Matrices are capital letters.', strftime('%Y-%m-%dT%H:%M:%SZ', 'now'), 'cardinal'),
    ('default', 'vector', '\vec{x}',
     '["\\mathbf{1}", "\\mathbf{b}", "\\mathbf{e}", "\\mathbf{u}", "\\mathbf{v}", "\\mathbf{w}", "\\mathbf{x}", "\\mathbf{y}", "\\mathbf{z}", "\\boldsymbol{1}", "\\boldsymbol{\\beta}", "\\boldsymbol{\\epsilon}", "\\boldsymbol{\\varepsilon}", "\\boldsymbol{\\mu}"]',
     'Vectors carry an arrow, and so does the vector of ones: `\vec{1}`.', strftime('%Y-%m-%dT%H:%M:%SZ', 'now'), 'cardinal');
