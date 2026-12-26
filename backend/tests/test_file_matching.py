import pytest

from agents.retrieval import RetrievalAgent

FILES = ["annual-report-2024.pdf", "annual-report-2025.pdf", "sales.xlsx"]


@pytest.mark.parametrize("question, files", [
    ("Compare the 2024 and 2025 reports.", FILES[:2]),
    ("Summarize the 2025 annual report", [FILES[1]]),
    ("What do the sales show?", [FILES[2]]),
    ("What are the biggest risks?", []),
])
def test_files_are_found_by_the_words_in_their_names(question, files):
    agent = RetrievalAgent.__new__(RetrievalAgent)
    agent.list_known_files = lambda: FILES
    assert agent._match_files_in_question(question) == files
