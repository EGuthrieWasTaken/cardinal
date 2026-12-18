-- Custom widgets: one-off interactive widgets an agent writes for a course when no library widget fits.
-- A widget is named within its course and referred to from a card as `custom:<course>/<name>`.

-- The widget row says which revision is the newest; the content lives in the revisions.
CREATE TABLE custom_widgets (
    course_id  TEXT NOT NULL REFERENCES courses(id),
    name       TEXT NOT NULL,
    latest_rev INTEGER NOT NULL,
    PRIMARY KEY (course_id, name)
);

-- Every version of every custom widget, newest last. A change is a new row; no row is ever changed
-- or removed, so a rollback writes the old content as a new revision. `params_json` is the JSON
-- Schema the card's `widget.params` are checked against and `readouts_json` the list of
-- `{name, note}` the widget reports; `height` is the frame's height in pixels.
CREATE TABLE custom_widget_revisions (
    course_id     TEXT NOT NULL,
    name          TEXT NOT NULL,
    rev           INTEGER NOT NULL,
    time          TEXT NOT NULL,
    client        TEXT NOT NULL,
    op            TEXT NOT NULL CHECK (op IN ('create', 'update', 'rollback')),
    title         TEXT NOT NULL,
    description   TEXT NOT NULL,
    code          TEXT NOT NULL,
    params_json   TEXT NOT NULL,
    readouts_json TEXT NOT NULL,
    height        INTEGER NOT NULL,
    PRIMARY KEY (course_id, name, rev),
    FOREIGN KEY (course_id, name) REFERENCES custom_widgets(course_id, name)
);

CREATE TRIGGER custom_widget_revisions_no_update BEFORE UPDATE ON custom_widget_revisions
BEGIN
    SELECT RAISE(ABORT, 'custom widget revisions are append-only');
END;

CREATE TRIGGER custom_widget_revisions_no_delete BEFORE DELETE ON custom_widget_revisions
BEGIN
    SELECT RAISE(ABORT, 'custom widget revisions are append-only');
END;
