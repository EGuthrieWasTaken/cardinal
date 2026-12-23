-- How a custom widget revision fared in the browser check (the render walk-through): one row per
-- revision, `ok = 1` when it passed. A check can be run again, so a row may be replaced, unlike the
-- revisions it describes. Learners get the newest revision that passed.
CREATE TABLE custom_widget_checks (
    course_id     TEXT NOT NULL,
    name          TEXT NOT NULL,
    rev           INTEGER NOT NULL,
    time          TEXT NOT NULL,
    ok            INTEGER NOT NULL CHECK (ok IN (0, 1)),
    findings_json TEXT NOT NULL,
    PRIMARY KEY (course_id, name, rev),
    FOREIGN KEY (course_id, name, rev) REFERENCES custom_widget_revisions(course_id, name, rev)
);
