from app.learning.reward import (levenshtein, normalized_edit_distance,
                                  split_sections, section_match_rate,
                                  edit_burden, draft_reward)


def test_levenshtein_basic():
    assert levenshtein("kitten", "sitting") == 3
    assert levenshtein("", "") == 0
    assert levenshtein("abc", "abc") == 0


def test_normalized_edit_distance_bounds():
    assert normalized_edit_distance("abc", "abc") == 0.0
    assert normalized_edit_distance("", "") == 0.0
    d = normalized_edit_distance("abc", "xyz")
    assert d == 1.0


def test_split_sections_uses_headers():
    md = "## A\nfoo\n## B\nbar\n"
    secs = split_sections(md)
    assert secs["A"] == "foo"
    assert secs["B"] == "bar"


def test_section_match_rate_counts_unchanged_sections():
    a = {"A": "x", "B": "y", "C": "z"}
    b = {"A": "x", "B": "Y CHANGED", "C": "z"}
    assert section_match_rate(a, b) == 2 / 3


def test_edit_burden_zero_for_identical():
    md = "## A\nfoo\n"
    assert edit_burden(md, md) == 0.0


def test_draft_reward_is_one_minus_burden():
    md = "## A\nfoo\n"
    assert draft_reward(md, md) == 1.0
