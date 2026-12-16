"""File names can come from the client (`target_files`), so agents that open
files by name must never leave the user's own data directory."""
import pytest

from agents.image import ImageAgent
from agents.vision_analysis import VisionAnalysisAgent


@pytest.fixture
def dirs(tmp_path):
    mine = tmp_path / "alice" / "data"
    theirs = tmp_path / "bob" / "data"
    mine.mkdir(parents=True)
    theirs.mkdir(parents=True)
    (mine / "own.png").write_bytes(b"alice-image")
    (theirs / "secret.png").write_bytes(b"bob-image")
    (theirs / "secret.pdf").write_bytes(b"bob-pdf")
    (mine / "link.png").symlink_to(theirs / "secret.png")
    return mine, theirs


def _escapes(theirs):
    return [
        "../../bob/data/secret.png",
        "../../bob/data/secret.pdf",
        str(theirs / "secret.png"),
        str(theirs / "secret.pdf"),
        "link.png",
        "",
        ".",
        "..",
        "bad\0name.png",
    ]


def test_image_agent_lists_nothing_outside_data_dir(dirs):
    mine, theirs = dirs
    agent = ImageAgent(None, mine)
    for name in _escapes(theirs):
        assert agent.list_images(name) == [], name


def test_image_agent_refuses_to_read_outside_data_dir(dirs):
    mine, theirs = dirs
    agent = ImageAgent(None, mine)
    for name in _escapes(theirs):
        with pytest.raises(ValueError):
            agent._extract_image_b64(name, {"standalone": True})


def test_image_agent_still_reads_own_files(dirs):
    mine, _ = dirs
    agent = ImageAgent(None, mine)
    refs = agent.list_images("own.png")
    assert agent._extract_image_b64("own.png", refs[0]) == ("YWxpY2UtaW1hZ2U=", "image/png")


def test_vision_analysis_refuses_to_read_outside_data_dir(dirs, monkeypatch):
    mine, theirs = dirs
    agent = VisionAnalysisAgent()
    read = []
    monkeypatch.setattr(agent, "analyze_bytes", lambda data, source_label: read.append(data) or {"success": True})
    for name in _escapes(theirs):
        assert agent.analyze_file(name, mine)["success"] is False, name
    assert read == []


def test_vision_analysis_still_reads_own_files(dirs, monkeypatch):
    mine, _ = dirs
    agent = VisionAnalysisAgent()
    read = []
    monkeypatch.setattr(agent, "analyze_bytes", lambda data, source_label: read.append(data) or {"success": True})
    assert agent.analyze_file("own.png", mine)["success"] is True
    assert read == [b"alice-image"]
