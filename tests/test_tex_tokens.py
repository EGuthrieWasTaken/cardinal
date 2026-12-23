"""Finding one TeX form inside another by its tokens (add-course-ingest, task 3.2)."""

from __future__ import annotations

import pytest

from cardinal.validation.tex_tokens import contains, tokens


@pytest.mark.parametrize("tex, form", [
    (r"\alpha_i", r"\alpha_i"),
    (r"Y_{ij} = \nu+\alpha_{i} + e_{ij}", r"\nu + \alpha_i"),       # spacing, and braces around one token
    (r"\nu \, + \; \alpha _ i", r"\nu + \alpha_i"),                  # spacing commands
    (r"\begin{aligned} Y &= \nu \\ &+ X \end{aligned}", r"Y = \nu"),  # alignment marks
    (r"\left( \mu + \tau_i \right)", r"(\mu + \tau_i)"),             # sized brackets
    (r"\bigl( \mu \bigr)", r"(\mu)"),
    (r"\mathbf x + 1", r"\mathbf{x}"),
    (r"\bm{\beta}", r"\boldsymbol{\beta}"),                          # two names of one command
    (r"a \lt b", "a < b"),
    (r"\frac{\text{SS}}{n - 1}", "n-1"),
    (r"\text{SS} / \text{df}", r"\text{SS}"),
    (r"x_12", "x_1"),                                                # TeX reads this as x_1 followed by 2
])
def test_a_form_is_found_however_it_is_spaced_and_braced(tex, form):
    assert contains(tex, form)


@pytest.mark.parametrize("tex, form", [
    (r"\alpha_{ij}", r"\alpha_i"),                 # the design's own example
    (r"\alphabet", r"\alpha"),
    (r"\nu + \beta + \alpha_i", r"\nu + \alpha_i"),
    ("n - 10", "n - 1"),                           # a number is one token
    ("1.5", "1"),
    (r"\text{max of } y", "x"),                    # words are not symbols
    (r"\operatorname{Var}(y)", "V"),
    (r"\begin{pmatrix} 1 \end{pmatrix}", "p"),
    (r"\mathbf{X}", r"\mathbf{x}"),
    (r"\mathbf{12}", r"\mathbf{1}"),
    (r"a \\ b", "a b"),                            # a line break separates
    ("", "x"),
])
def test_a_form_is_not_found_in_something_that_only_looks_like_it(tex, form):
    assert not contains(tex, form)


@pytest.mark.parametrize("nothing", ["", "  ", r"\,", r"\quad", "{}", "&"])
def test_a_form_without_a_symbol_is_never_found(nothing):
    assert tokens(nothing) == () and not contains("x", nothing)


@pytest.mark.parametrize("broken", ["{", "}", "\\", r"\text{", r"\begin", "a_", "}}{{", r"\left"])
def test_broken_tex_is_read_without_failing(broken):
    tokens(broken)
