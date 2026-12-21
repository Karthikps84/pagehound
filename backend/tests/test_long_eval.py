import importlib.util
from pathlib import Path

import pytest

_spec = importlib.util.spec_from_file_location(
    "long_eval", Path(__file__).resolve().parent.parent / "eval" / "long_eval.py")
long_eval = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(long_eval)


@pytest.fixture
def docs(tmp_path):
    (tmp_path / "a.txt").write_text("START alpha " + "x" * 400 + " MIDDLE beta " + "x" * 400 + " END gamma")
    return tmp_path


def item(*groups, kind="summary", id="q"):
    return {"id": id, "kind": kind, "question": "?", "files": ["a.txt"], "must_contain": list(groups)}


def test_a_groups_position_comes_from_where_its_anchor_sits_in_the_document(docs):
    [loaded] = long_eval.load_items(
        [item({"any": ["alpha"], "anchor": "START"}, {"any": ["beta"], "anchor": "MIDDLE"}, {"any": ["gamma"], "anchor": "END"})], docs)
    assert [long_eval.third(g["position"]) for g in loaded["must_contain"]] == list(long_eval.THIRDS)


def test_an_anchor_that_is_not_in_the_document_is_an_error_not_a_silent_pass(docs):
    with pytest.raises(ValueError, match="anchor not found"):
        long_eval.load_items([item({"any": ["x"], "anchor": "NOT THERE"})], docs)


def test_a_missing_document_says_how_to_fetch_it(tmp_path):
    with pytest.raises(FileNotFoundError, match="fetch_long_docs"):
        long_eval.load_items([item({"any": ["x"], "anchor": "y"})], tmp_path)


def test_a_summary_that_only_covers_the_start_fails_on_the_last_third(docs):
    loaded = long_eval.load_items(
        [item({"any": ["alpha"], "anchor": "START"}, {"any": ["gamma", "end part"], "anchor": "END"})], docs)[0]
    result = long_eval.score(loaded, "It starts with Alpha and goes on.", [])
    assert result["passed"] is False
    assert [(g["third"], g["passed"]) for g in result["groups"]] == [("first third", True), ("last third", False)]
    assert long_eval.score(loaded, "Alpha ... and the End part.", [])["passed"] is True


def test_the_expected_source_must_be_cited(docs):
    loaded = long_eval.load_items([item({"any": ["alpha"], "anchor": "START"})], docs)[0]
    loaded["expect_source"] = "a.txt"
    assert long_eval.score(loaded, "alpha", ["b.txt"])["problems"] == ["did not cite a.txt"]
    assert long_eval.score(loaded, "alpha", ["a.txt"])["passed"] is True


def test_summary_reports_pass_rates_by_kind_and_by_position():
    r = lambda kind, third, ok, secs: {  # noqa: E731
        "kind": kind, "passed": ok, "groups": [{"third": third, "passed": ok}], "seconds": secs,
        "low_confidence": not ok, "revised": False}
    s = long_eval.summarise([r("summary", "first third", True, 10), r("summary", "last third", False, 30),
                             r("fact", "last third", True, 5)])
    assert s["by_kind"] == {"fact": 1.0, "summary": 0.5}
    assert s["by_position"]["summary: last third"] == 0.0 and s["by_position"]["fact: last third"] == 1.0
    assert s["low_confidence"] == round(1 / 3, 3) and s["seconds_p50"] == 10


def test_the_baseline_comparison_shows_what_got_better_and_which_questions_flipped():
    before = {"score": 0.5, "by_position": {"summary: last third": 0.0}}
    now = {"score": 1.0, "by_position": {"summary: last third": 1.0}}
    lines = long_eval.compare(now, before, [{"id": "s1", "passed": True}], [{"id": "s1", "passed": False}])
    text = "\n".join(lines)
    assert "▲ summary: last third" in text and "0% →" in text and "s1: fail → PASS" in text
