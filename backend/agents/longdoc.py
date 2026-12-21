"""Reading a whole document that is too long for one prompt.

A file that fits the budget is passed through untouched. A longer one is cut, in order, into windows; each
window is condensed to notes (in parallel), and the notes are joined, condensing again if they are still too
long. Nothing is sampled or skipped, so the end of a file counts as much as the start.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from langchain_core.output_parsers import StrOutputParser

import config
from orchestration.model_router import RoutedChain, TaskModelRouter
from prompts.prompt_library import NOTES_PROMPT
from utils.logger import get_logger

logger = get_logger("longdoc")

MIN_NOTE_CHARS = 600
MAX_LEVELS = 3  # condense the notes at most this many times


@dataclass
class _Part:
    text: str
    lo: int | None = None  # first and last page this text covers, when known
    hi: int | None = None
    name: str = ""


def _page(chunk) -> int | None:
    page = chunk.metadata.get("page")
    return page if isinstance(page, int) else None


def _windows(parts: list[_Part], size: int) -> list[list[_Part]]:
    groups: list[list[_Part]] = [[]]
    used = 0
    for part in parts:
        if groups[-1] and used + len(part.text) > size:
            groups.append([])
            used = 0
        groups[-1].append(part)
        used += len(part.text)
    return groups


def _name(group: list[_Part], index: int, count: int) -> str:
    los = [p.lo for p in group if p.lo is not None]
    his = [p.hi for p in group if p.hi is not None]
    if los and his:
        lo, hi = min(los), max(his)
        return f"page {lo}" if lo == hi else f"pages {lo}-{hi}"
    return f"part {index + 1} of {count}"


def _render(parts: list[_Part]) -> str:
    return "\n\n".join(f"[{p.name}]\n{p.text}" if p.name else p.text for p in parts)


class WholeFileReader:
    def __init__(self, fast_llm, primary_llm, model_router: TaskModelRouter, task: str):
        self.chain = RoutedChain(model_router, task, {
            "fast": NOTES_PROMPT | fast_llm | StrOutputParser(),
            "primary": NOTES_PROMPT | primary_llm | StrOutputParser(),
        })

    def _note(self, text: str, name: str, focus: str, limit: int) -> tuple[str, bool]:
        try:
            note = self.chain.invoke({"focus": focus, "label": name, "text": text, "limit": limit}).strip()
            if note:
                return note, False
        except Exception as exc:  # one flaky call must not sink the whole summary
            logger.warning("Could not condense %s: %s", name, exc)
        return text[:limit], True  # fall back to the start of that part, and say so in the notes below

    def read(self, chunks: list, focus: str, budget: int) -> tuple[str, dict]:
        """Text of roughly `budget` characters that covers every chunk, plus what was and wasn't read."""
        parts = [_Part(c.page_content, _page(c), _page(c)) for c in chunks]
        total = sum(len(p.text) for p in parts)
        info = {"chars": total, "condensed": False, "degraded": 0, "unread_fraction": 0.0}
        if total <= budget:
            return "\n\n".join(p.text for p in parts), info

        info["condensed"] = True
        for _ in range(MAX_LEVELS):
            groups = _windows(parts, config.LONGDOC_WINDOW_CHARS)
            if len(groups) > config.LONGDOC_MAX_WINDOWS:
                read = sum(len(p.text) for g in groups[: config.LONGDOC_MAX_WINDOWS] for p in g)
                info["unread_fraction"] = round(1 - read / total, 2)
                groups = groups[: config.LONGDOC_MAX_WINDOWS]
            limit = max(MIN_NOTE_CHARS, budget // len(groups))
            names = [_name(g, i, len(groups)) for i, g in enumerate(groups)]
            texts = ["\n\n".join(p.text for p in g) for g in groups]
            with ThreadPoolExecutor(max_workers=config.LONGDOC_WORKERS) as pool:
                notes = list(pool.map(lambda a: self._note(a[0], a[1], focus, limit), zip(texts, names)))
            info["degraded"] += sum(failed for _, failed in notes)
            parts = [
                _Part(note, min((p.lo for p in g if p.lo is not None), default=None),
                      max((p.hi for p in g if p.hi is not None), default=None), name)
                for g, name, (note, _) in zip(groups, names, notes)
            ]
            if sum(len(p.text) for p in parts) <= budget:
                break
        else:
            each = max(MIN_NOTE_CHARS, budget // len(parts))
            parts = [_Part(p.text[:each], p.lo, p.hi, p.name) for p in parts]

        text = _render(parts)
        if info["unread_fraction"]:
            text += (f"\n\n(Note: this document is very long. About {round(info['unread_fraction'] * 100)}% of it, "
                     "the last part, could not be read, so this does not cover it.)")
        if info["degraded"]:
            text += f"\n\n(Note: {info['degraded']} part(s) could not be condensed and are shown in less detail.)"
        logger.info("Read %d chars in %d part(s) (degraded=%d, unread=%s)", total, len(parts), info["degraded"],
                    info["unread_fraction"])
        return text, info

    def context_for(self, files: list, fetch, focus: str, budget: int, empty: str) -> tuple[str, dict]:
        """One labelled block per file, each read in full. `fetch(name, None)` returns a file's chunks in order."""
        per_file = budget // max(len(files), 1)
        blocks, coverage = [], {}
        for name in files:
            chunks = fetch(name, None)
            if chunks:
                text, coverage[name] = self.read(chunks, focus, per_file)
                blocks.append(f"=== {name} ===\n{text}")
        return ("\n\n".join(blocks) if blocks else empty), coverage
