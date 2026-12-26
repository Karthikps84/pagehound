import json
from types import SimpleNamespace

import pandas as pd
import pytest

from agents import tabular
from agents.memory import MemoryAgent
from agents.router import RouterAgent
from graph.workflow import MultiAgentSystem
from loaders.document_loader import _load_single_file


@pytest.fixture
def sales(tmp_path):
    path = tmp_path / "sales.csv"
    rows = "".join(f"{r},{v}\n" for r, base in (("north", 100), ("south", 200)) for v in range(base, base + 600))
    path.write_text("region,sales\n" + rows)
    return path


def _ask(plan):
    return lambda _inputs: f"```json\n{json.dumps(plan)}\n```"


@pytest.mark.parametrize("plan, expected", [
    ({"op": "sum", "column": "Sales", "filters": [{"column": "region", "op": "==", "value": "North"}]}, "239,700"),
    ({"op": "max", "column": "sales"}, "799"),
    ({"op": "count", "filters": [{"column": "sales", "op": ">", "value": "700"}]}, "99"),
    ({"op": "sum", "column": "sales", "group_by": "region"}, "- south: **299,700**\n- north: **239,700**"),
])
def test_calculates_over_every_row(sales, plan, expected):
    assert expected in tabular.calculate("total?", [sales], [], _ask(plan))["answer"]


def test_never_guesses_when_the_plan_does_not_fit(sales):
    for plan in ({"op": "sum", "column": "profit"}, {"op": "unsupported"}, {"op": "sum", "column": "region"}):
        assert tabular.calculate("total?", [sales], [], _ask(plan))["answer"] == tabular.UNSUPPORTED


def test_other_questions_take_the_normal_path(sales, tmp_path):
    assert tabular.calculate("total?", [sales], [], _ask({"op": "none"})) is None
    assert tabular.calculate("total?", [sales], [], lambda _: "not json") is None
    assert tabular.calculate("total?", [tmp_path / "notes.md"], [], _ask({"op": "max"})) is None


def test_currency_text_is_read_as_numbers():
    tables = [("t.xlsx / S", pd.DataFrame({"cost": ["€1,200", "€300", "n/a"]}))]
    answer, _ = tabular.run({"op": "sum", "column": "cost"}, tables)
    assert "1,500" in answer and "1 rows had no number" in answer


@pytest.mark.parametrize("name", ["latin.txt", "latin.csv"])
def test_windows_encoded_files_are_read(tmp_path, name):
    (tmp_path / name).write_bytes("name\nSeñor Muñoz\n".encode("latin-1"))
    assert "Muñoz" in _load_single_file(tmp_path / name)[0].page_content


def test_the_word_figure_does_not_skip_the_calculator(sales):
    system = MultiAgentSystem.__new__(MultiAgentSystem)
    system.router = RouterAgent.__new__(RouterAgent)
    system.router._known_files_fn = lambda: [sales.name]
    system.retrieval = SimpleNamespace(list_known_files=lambda: [sales.name])
    system.planner = SimpleNamespace(is_compound=lambda q: False)
    system.data_dir = sales.parent
    system.table_planner = SimpleNamespace(invoke=_ask({"op": "mean", "column": "sales"}))
    result = system._table_result("What is the average sales figure?", None, None, MemoryAgent())
    assert result["route"] == "table" and "449.50" in result["answer"]


@pytest.mark.parametrize("closest, route", [("report.pdf", None), ("sales.csv", "table")])
def test_a_document_beside_the_sheet_can_answer_how_many(sales, closest, route):
    files = [sales.name, "report.pdf"]
    system = MultiAgentSystem.__new__(MultiAgentSystem)
    system.router = RouterAgent.__new__(RouterAgent)
    system.router._known_files_fn = lambda: files
    hit = SimpleNamespace(metadata={"source_file": closest})
    system.retrieval = SimpleNamespace(
        list_known_files=lambda: files,
        pipeline=SimpleNamespace(retrieve=lambda question: SimpleNamespace(docs=[hit])),
    )
    system.planner = SimpleNamespace(is_compound=lambda q: False)
    system.data_dir = sales.parent
    system.table_planner = SimpleNamespace(invoke=_ask({"op": "count"}))
    result = system._table_result("How many were there?", None, None, MemoryAgent())
    assert (result and result["route"]) == route
