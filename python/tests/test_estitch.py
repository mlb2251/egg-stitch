"""Tests for the estitch bindings."""

import estitch
import pytest

PROGRAMS = [f"(f (g a (h {x} b)) (g c d))" for x in ("p", "q", "r", "s", "t")]


def test_compress_finds_an_abstraction():
    result = estitch.compress(PROGRAMS, search="best-first")
    assert result["original_programs"] == PROGRAMS
    assert len(result["library"]) == 1
    assert result["rewritten_programs"] == [
        f"(fn_0 {x})" for x in ("p", "q", "r", "s", "t")
    ]
    assert result["final_cost"] < result["initial_cost"]


def test_options_reach_the_search():
    result = estitch.compress(PROGRAMS, search="best-first", num_abstractions=0)
    assert "library" not in result
    result = estitch.compress(
        PROGRAMS, search="smc", num_steps=20, num_particles=100, temperature=10.0, seed=0
    )
    assert result["search"] == "smc"


def test_rules_are_applied():
    rules = ["zero: (+ ?a 0) => ?a"]
    result = estitch.compress(["(+ (f x) 0)"], search="best-first", rules=rules)
    assert result["cost_after_rewrites"] < result["initial_cost"]


def test_nothing_is_printed(capfd):
    estitch.compress(PROGRAMS, search="best-first")
    assert capfd.readouterr() == ("", "")


@pytest.mark.parametrize(
    "kwargs, message",
    [
        ({"search": "nonsense"}, "nonsense"),
        ({"search": "best-first", "not_a_flag": 1}, "--not-a-flag"),
        ({"search": "best-first", "rules": ["no arrow: (f a)"]}, "missing arrow"),
        ({"search": "smc", "num_steps": 5}, "--temperature"),
    ],
)
def test_bad_input_raises_value_error(kwargs, message):
    with pytest.raises(ValueError, match=message):
        estitch.compress(PROGRAMS, **kwargs)


def test_bare_string_is_rejected():
    with pytest.raises(TypeError):
        estitch.compress("(f a)", search="best-first")
