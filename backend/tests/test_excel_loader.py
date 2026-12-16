"""Spreadsheets must come out as searchable text. A loader error is only logged, so nothing else would notice."""
from pathlib import Path

import openpyxl

from loaders.document_loader import _load_single_file


def _workbook(path: Path, sheets: dict) -> Path:
    book = openpyxl.Workbook()
    book.remove(book.active)
    for name, rows in sheets.items():
        sheet = book.create_sheet(name)
        for row in rows:
            sheet.append(row)
    book.save(path)
    return path


def test_xlsx_rows_keep_their_column_names(tmp_path):
    path = _workbook(tmp_path / "farm.xlsx", {"Harvest": [["crop", "tonnes"], ["wheat", 4821], ["barley", 1377]]})
    docs = _load_single_file(path)
    assert [d.page_content for d in docs] == [
        "Sheet: Harvest\ncrop: wheat\ntonnes: 4821",
        "Sheet: Harvest\ncrop: barley\ntonnes: 1377",
    ]
    assert all(d.metadata["source_file"] == "farm.xlsx" and d.metadata["structured"] for d in docs)


def test_every_sheet_is_read(tmp_path):
    path = _workbook(tmp_path / "farm.xlsx", {
        "Harvest": [["crop"], ["wheat"]],
        "Machines": [["model"], ["tractor"]],
    })
    assert {d.metadata["sheet"] for d in _load_single_file(path)} == {"Harvest", "Machines"}


def test_blank_cells_rows_and_sheets_are_skipped(tmp_path):
    path = _workbook(tmp_path / "farm.xlsx", {
        "Harvest": [["crop", "note"], ["wheat", None], [None, None], ["barley", "late"]],
        "Empty": [],
    })
    assert [d.page_content for d in _load_single_file(path)] == [
        "Sheet: Harvest\ncrop: wheat",
        "Sheet: Harvest\ncrop: barley\nnote: late",
    ]


def test_sheet_with_a_single_row_is_not_lost(tmp_path):
    path = _workbook(tmp_path / "note.xlsx", {"Note": [["Service the combine before July"]]})
    assert [d.page_content for d in _load_single_file(path)] == ["Sheet: Note\nService the combine before July"]


def test_legacy_xls():
    docs = _load_single_file(Path(__file__).parent / "fixtures" / "harvest.xls")
    assert len(docs) == 2
    assert "crop: wheat" in docs[0].page_content and "4821" in docs[0].page_content
