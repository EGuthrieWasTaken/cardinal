"""Tasks 2.1-2.5: the validator and its CLI."""

import json
import subprocess
import sys

import pytest

from cardinal import content
from cardinal.validation import ERROR, WARNING, publish_card, validate_lesson, validate_path
from cardinal.validation.computation import ComputationError, evaluate
from helpers import clone, concept, drill, lesson, mc, numeric, try_it, where


def msgs(findings):
    return " | ".join(f"{f.severity}:{f.card_id}:{f.field}:{f.message}" for f in findings)


# ---- 2.1 CLI and findings --------------------------------------------------

def _fixture_one_error_one_warning(tmp_path):
    bad = numeric("q-bad")
    del bad["sources"]                                   # error: no source and not added
    warn = concept("c-acr", body="The MGF is useful.")   # warning: unexpanded acronym
    p = tmp_path / "lesson.json"
    content.write_lesson(p, lesson(warn, bad))
    return p


def test_cli_prints_findings_as_json(tmp_path):
    p = _fixture_one_error_one_warning(tmp_path)
    r = subprocess.run([sys.executable, "-m", "cardinal.cli", "validate", str(p), "--format", "json"],
                       capture_output=True, text=True)
    findings = json.loads(r.stdout)
    assert r.returncode == 1
    assert sorted(f["severity"] for f in findings) == ["error", "warning"]
    for f in findings:
        assert {"severity", "card_id", "field", "message"} <= set(f)
    err = next(f for f in findings if f["severity"] == "error")
    assert (err["card_id"], err["field"]) == ("q-bad", "sources")


def test_cli_prints_text_and_exits_zero_with_only_warnings(tmp_path):
    p = tmp_path / "w.json"
    content.write_lesson(p, lesson(concept("c-acr", body="The MGF is useful.")))
    r = subprocess.run([sys.executable, "-m", "cardinal.cli", "validate", str(p)], capture_output=True, text=True)
    assert r.returncode == 0
    assert "WARNING" in r.stdout and "MGF" in r.stdout and "0 error(s), 1 warning(s)" in r.stdout


def test_finding_names_card_and_field():
    f = where(validate_lesson(lesson(mc(explanation="Bad \\(\\frac{1}{2\\)."))), card_id="q-mc", field="explanation")
    assert f and f[0].severity == ERROR


def test_validate_a_folder_and_duplicate_ids_across_lessons(tmp_path):
    a, b = lesson(concept("dup")), lesson(concept("dup"))
    b["id"] = "other-lesson"
    content.write_lesson(tmp_path / "a.json", a)
    content.write_lesson(tmp_path / "b.json", b)
    report = validate_path(tmp_path)
    assert where(report.findings, field="id", severity=ERROR), msgs(report.findings)
    assert any("already used" in f.message for f in report.findings)


def test_invalid_json_and_missing_path_are_findings(tmp_path):
    (tmp_path / "x.json").write_text("{nope", encoding="utf-8")
    assert validate_path(tmp_path).errors
    assert validate_path(tmp_path / "missing").errors


# ---- 2.2 schema, control characters, TeX, `<` ---------------------------------

def test_schema_missing_tolerance_names_the_field():
    c = numeric()
    del c["tolerance"]
    f = where(validate_lesson(lesson(c)), card_id="q-num", field="tolerance")
    assert f and f[0].severity == ERROR


def test_schema_unknown_type_lists_allowed_types():
    f = where(validate_lesson(lesson(concept(type="essay"))), field="type")
    assert f and "multiple-choice" in f[0].message


def test_schema_six_options_states_range():
    f = validate_lesson(lesson(mc(options=[{"text": str(i)} for i in range(6)])))
    assert any("between 2 and 5" in x.message for x in f)


def test_correct_index_out_of_range():
    f = where(validate_lesson(lesson(mc(correct=4))), field="correct")
    assert f and f[0].severity == ERROR


def test_duplicate_card_id_in_lesson():
    f = validate_lesson(lesson(concept("same"), concept("same")))
    assert any("duplicate card id" in x.message for x in f)


def test_clean_lesson_has_no_findings():
    assert validate_lesson(lesson(concept(), try_it(), mc(), numeric(), drill())) == []


def test_control_character_failing_and_passing():
    bad = concept(body="Use \tfrac{1}{2} here.")
    f = where(validate_lesson(lesson(bad)), field="body", severity=ERROR)
    assert f and "tfrac" in (f[0].fix or "")
    assert not validate_lesson(lesson(concept(body="Use \\tfrac{1}{2} here.\nNew line.")))


def test_lost_big_and_beta_are_suggested():
    f = validate_lesson(lesson(concept(body="a\x08eta and \x08ig(")))
    fixes = " ".join(x.fix or "" for x in f)
    assert "\\beta" in fixes and "\\big" in fixes


def test_tex_unbalanced_braces_is_an_error():
    f = where(validate_lesson(lesson(concept(body=r"See \(\frac{1}{2\)."))), field="body")
    assert f and f[0].severity == ERROR and r"\(\frac{1}{2\)" in f[0].message
    assert f[0].card_id == "c-one"


def test_reveal_text_is_checked_like_the_other_text_fields():
    f = where(validate_lesson(lesson(try_it(reveal=r"Then \(\frac{1}{2\)."))), field="reveal")
    assert f and f[0].severity == ERROR and f[0].card_id == "t-one"


@pytest.mark.parametrize("expr", [
    r"\(\left( x \)", r"\(x \right)\)", r"\(\begin{pmatrix} 1 \end{bmatrix}\)",
    r"\(\begin{pmatrix} 1\)", r"\(x}\)", r"\(x\)\)".replace(r"\)\)", r"\) \)"),
])
def test_tex_structural_errors(expr):
    assert any(x.severity == ERROR for x in validate_lesson(lesson(concept(body=expr))))


@pytest.mark.parametrize("expr", [
    r"\(\left( \frac{a}{b} \right)\)", r"\[\begin{pmatrix} 1 & 2 \\ 3 & 4 \end{pmatrix}\]",
    r"\(\{x : x \lt 1\}\)", r"\(\bar{x}_{i}^{2}\)", r"Two \\ backslashes \\[2pt] outside",
    "A price of $5 is not TeX",
])
def test_tex_that_is_fine(expr):
    assert validate_lesson(lesson(concept(body=expr))) == []


def test_tex_unclosed_delimiter():
    f = validate_lesson(lesson(concept(body=r"Oops \(x + 1")))
    assert any("never closed" in x.message for x in f)


def test_bare_less_than_in_tex_is_a_warning_suggesting_lt():
    f = where(validate_lesson(lesson(concept(body=r"We want \(p < 0.05\)."))), severity=WARNING)
    assert f and "\\lt" in f[0].fix
    assert not validate_lesson(lesson(concept(body=r"We want \(p \lt 0.05\).")))
    assert not validate_lesson(lesson(concept(body="1 < 2 outside of TeX")))


def test_printout_stimulus_is_not_tex_or_acronym_checked():
    c = drill(stimulus_kind="printout", stimulus="PROC REG DATA=x;  Pr < .0001  \\( \n DF   SS")
    assert not [f for f in validate_lesson(lesson(c)) if f.severity == ERROR and f.field == "stimulus"]
    assert not where(validate_lesson(lesson(c)), field="stimulus", severity=WARNING)


# ---- 2.3 acronyms and sources ---------------------------------------------------

def test_source_check():
    c = concept()
    del c["sources"]
    f = where(validate_lesson(lesson(c)), field="sources")
    assert f and f[0].severity == ERROR
    c["added"] = True
    assert not validate_lesson(lesson(c))
    assert not validate_lesson(lesson(concept(sources=[{"location": "s.pdf", "page": "12:30"}])))


def test_unexpanded_acronym_warns_on_the_first_card_only():
    f = validate_lesson(lesson(concept("c-1", body="The MGF is useful."), concept("c-2", body="The MGF again.")))
    assert [(x.card_id, x.severity) for x in f] == [("c-1", WARNING)]
    assert "MGF" in f[0].message


def test_expanded_acronym_reports_nothing():
    c1 = concept("c-1", body="The moment generating function (MGF) is useful.")
    c2 = concept("c-2", body="The MGF again.")
    assert validate_lesson(lesson(c1, c2)) == []
    c3 = concept("c-3", body="MGF (moment generating function) is useful.")
    assert validate_lesson(lesson(c3)) == []


def test_acronym_first_use_order_across_chapters_and_fields():
    # Chapter 2's card comes later in the lesson even though its id sorts first.
    ch1 = {"id": "ch-1", "title": "One", "cards": [concept("z-card", body="Plain.", explanation="x") ]}
    ch1["cards"][0].pop("explanation")
    ch2 = {"id": "ch-2", "title": "Two", "cards": [
        concept("a-card", body="First mention of the OLS fit."),
        concept("b-card", body="The OLS fit (ordinary least squares) is late."),
    ]}
    f = validate_lesson(lesson(chapters=[ch1, ch2]))
    assert [(x.card_id, x.field) for x in f] == [("a-card", "body")]
    # within a card, the body comes before the explanation
    q = mc("q-1", body="Define it.", explanation="The AIC (Akaike information criterion) is used.")
    assert validate_lesson(lesson(q)) == []
    q2 = mc("q-2", body="The AIC is used.", explanation="The AIC (Akaike information criterion).")
    assert [x.field for x in validate_lesson(lesson(q2))] == ["body"]


def test_course_acronym_list_exempts():
    assert validate_lesson(lesson(concept(body="We use ANOVA and SAS."), acronyms=("ANOVA", "SAS"))) == []


def test_acronyms_inside_tex_are_ignored():
    assert validate_lesson(lesson(concept(body=r"Take \(\mathrm{SSE}\) over \(n\)."))) == []


# ---- 2.4 computations -------------------------------------------------------------

def test_correct_computation_passes():
    assert not validate_lesson(lesson(numeric(computation="1 - norm.cdf(2)")))
    assert evaluate("binom.pmf(3, 10, 0.4)") == pytest.approx(0.2150, abs=1e-4)
    assert evaluate("sqrt(2) * pi / factorial(3) + comb(5, 2)") == pytest.approx(10.7405, abs=1e-3)
    assert evaluate("t.ppf(0.975, df=10)") == pytest.approx(2.2281, abs=1e-4)


def test_wrong_computation_shows_both_values():
    f = where(validate_lesson(lesson(numeric(computation="1 - norm.cdf(1.96)"))), field="answer")
    assert f and f[0].severity == ERROR
    assert "0.0228" in f[0].message and "0.025" in f[0].message


def test_relative_tolerance_in_comparison():
    c = numeric(answer=100.0, tolerance={"value": 0.01, "kind": "relative"}, computation="100.9")
    assert not validate_lesson(lesson(c))
    c = numeric(answer=100.0, tolerance={"value": 0.01, "kind": "relative"}, computation="102")
    assert validate_lesson(lesson(c))


@pytest.mark.parametrize("expr", [
    "__import__('os').system('echo hi')", "open('/etc/passwd')", "os.system('x')", "eval('1')",
    "norm.__class__", "(lambda: 1)()", "[1, 2]", "'a' * 3", "x + 1", "norm.rvs(1)",
    "sqrt.__call__(4)", "print(1)", "1 if 1 else 2", "a.b.c(1)",
])
def test_disallowed_computations_error_and_run_nothing(expr, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    f = where(validate_lesson(lesson(numeric(computation=expr))), field="computation")
    assert f and f[0].severity == ERROR
    with pytest.raises(ComputationError) as ei:
        evaluate(expr)
    assert ei.value.disallowed


def test_disallowed_call_has_no_side_effects(tmp_path):
    marker = tmp_path / "ran"
    with pytest.raises(ComputationError):
        evaluate(f"__import__('pathlib').Path({str(marker)!r}).write_text('x')")
    assert not marker.exists()


def test_computation_errors_that_are_not_disallowed():
    for expr in ("1 / 0", "log(-1)", "sqrt(", "factorial(10**8)", "9 ** 9 ** 9", "norm.cdf()"):
        with pytest.raises(ComputationError):
            evaluate(expr)


# ---- 2.5 spoken summary and the draft gate ---------------------------------------------

def test_spoken_summary_symbol_warning():
    f = where(validate_lesson(lesson(concept(spoken_summary="The variance is σ² here."))), field="spoken_summary")
    assert f and f[0].severity == WARNING and "sigma squared" in f[0].fix


def test_spoken_summary_tex_and_clean():
    assert validate_lesson(lesson(concept(spoken_summary=r"The mean is \(\bar{x}\)."))) 
    assert not validate_lesson(lesson(concept(spoken_summary="The variance is sigma squared.")))


def test_publishing_a_card_with_an_error_is_refused():
    bad = concept("c-bad", body=r"\(\frac{1}{2\)")
    doc = lesson(bad)
    r = publish_card(doc, "c-bad")
    assert not r.published
    assert r.lesson["chapters"][0]["cards"][0]["status"] == "draft"
    assert any(f.severity == ERROR for f in r.findings)


def test_publishing_with_only_warnings_is_allowed():
    doc = lesson(concept("c-w", body="The MGF is useful."))
    r = publish_card(doc, "c-w")
    assert r.published
    assert r.lesson["chapters"][0]["cards"][0]["status"] == "published"
    assert [f.severity for f in r.findings] == [WARNING]
    assert doc["chapters"][0]["cards"][0]["status"] == "draft"  # the input is untouched


def test_gate_ignores_errors_in_other_cards():
    doc = lesson(concept("c-ok"), concept("c-bad", body=r"\(\frac{1}{2\)"))
    assert publish_card(doc, "c-ok").published


def test_gate_unknown_card():
    assert not publish_card(lesson(concept()), "nope").published


# ---- widgets --------------------------------------------------------------------------------

def test_widget_params_checked_against_widget_schema():
    ok = try_it(widget={"name": "test-widget", "params": {"family": "t", "n": 3}})
    assert not validate_lesson(lesson(ok))
    bad = try_it(widget={"name": "test-widget", "params": {"family": "cauchy"}})
    f = where(validate_lesson(lesson(bad)), field="widget.params.family")
    assert f and "normal" in f[0].message and "family" in f[0].message
    extra = try_it(widget={"name": "test-widget", "params": {"colour": "red"}})
    assert any("colour" in x.message for x in validate_lesson(lesson(extra)))
    unknown = try_it(widget={"name": "no-such-widget", "params": {}})
    assert any("unknown widget" in x.message for x in validate_lesson(lesson(unknown)))


def test_a_custom_widget_is_not_judged_without_the_course_that_holds_it():
    """A lesson file alone cannot say what a course's custom widgets are; the server checks those (see the MCP tests)."""
    card = try_it(widget={"name": "custom:a-course/doubler", "params": {"n": 3}}, target={"anything": {"gte": 1}})
    assert not validate_lesson(lesson(card))


def test_target_must_name_a_widget_readout():
    ok = try_it(target={"leverage": {"gte": 0.5}})
    assert not validate_lesson(lesson(ok))
    bad = try_it(target={"nonsense": {"gte": 0.5}})
    assert where(validate_lesson(lesson(bad)), field="target.nonsense")
