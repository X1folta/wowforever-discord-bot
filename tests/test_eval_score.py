import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("run_eval", Path(__file__).parent.parent / "eval" / "run_eval.py")
run_eval = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run_eval)


def checks(case, answer):
    return run_eval.score(case, {"answer": answer, "answered": True}, None)


def test_contains_accepts_alternatives():
    case = {"contains": [["Blackrock", "Schwarzfels"]]}
    assert checks(case, "unterhalb des Schwarzfelsvulkans")["contains"]
    assert checks(case, "im Blackrock")["contains"]
    assert not checks(case, "im Vulkan")["contains"]


def test_contains_still_requires_every_entry():
    case = {"contains": ["Leinenstoff", ["Grobes Sprengpulver", "Coarse Blasting Powder"]]}
    assert checks(case, "Leinenstoff und Coarse Blasting Powder")["contains"]
    assert not checks(case, "nur Leinenstoff")["contains"]


def test_contains_any_needs_one_fact():
    case = {"contains_any": [["Durotan"], ["Kriegshäuptling", "Warchief"], ["Orgrimmar"]]}
    assert checks(case, "Thrall ist der Warchief der Horde")["contains_any"]
    assert not checks(case, "Thrall ist ein Orc")["contains_any"]
    assert "contains" not in checks(case, "x")


def test_contains_any_with_min():
    case = {"contains_any": {"min": 2, "facts": [["Blackrock", "Schwarzfels"], ["Feuerlande", "Firelands"], ["Molten Core"]]}}
    assert checks(case, "Er lebt unter dem Schwarzfels und stammt aus den Feuerlanden")["contains_any"]
    assert not checks(case, "Er lebt unter dem Schwarzfels")["contains_any"]


def test_alternatives_of_one_fact_count_once():
    case = {"contains_any": {"min": 2, "facts": [["Feuerfürst", "Feuerlord", "Firelord"], ["Feuerlande"]]}}
    assert not checks(case, "der Feuerlord, auch Firelord genannt")["contains_any"]
