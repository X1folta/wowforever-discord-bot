import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("compare", Path(__file__).parent.parent / "eval" / "compare.py")
compare = importlib.util.module_from_spec(spec)
spec.loader.exec_module(compare)


def run(case_id, ok):
    return {"id": case_id, "question": f"Frage {case_id}", "answer": "x", "checks": {"contains": ok}}


def test_regressions_count_only_shared_cases():
    old = {"summary": {"all_checks": 0.5}, "results": [run("a", True), run("b", False)]}
    new = {"summary": {"all_checks": 0.75}, "results": [run("a", False), run("b", True), run("c", True)]}
    lines, regressed = compare.compare(old, new)
    text = "\n".join(lines)
    assert regressed
    assert "Rückschritte: 1" in text and "Verbesserungen: 1" in text and "Neue Fälle: 1" in text


def test_no_regression_when_nothing_got_worse():
    old = {"summary": {}, "results": [run("a", False)]}
    new = {"summary": {}, "results": [run("a", True)]}
    assert compare.compare(old, new)[1] is False


def test_version_mismatch_is_flagged():
    old = {"summary": {}, "results": [run("a", True)]}
    new = {"summary": {"goldset_version": 2}, "results": [run("a", True)]}
    text = "\n".join(compare.compare(old, new)[0])
    assert "Goldset-Version 1 gegen 2" in text


def test_same_version_has_no_warning():
    old = {"summary": {"goldset_version": 2}, "results": [run("a", True)]}
    new = {"summary": {"goldset_version": 2}, "results": [run("a", True)]}
    assert "Achtung" not in "\n".join(compare.compare(old, new)[0])
