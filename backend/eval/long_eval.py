"""Does a change help on long, real documents?

Indexes the documents in eval/long_docs/files (see eval/fetch_long_docs.py), asks the questions in
eval/long_eval_set.json, and reports pass rates by question kind and by where in the document the
needed fact sits (first, middle or last third). That second split is the point: a summary that only
reads the start of a file passes the first third and fails the last.

    python eval/long_eval.py                               # run and print the report
    python eval/long_eval.py --out results.json            # keep per-question results
    python eval/long_eval.py --baseline eval/long_eval_baseline.json   # show what got better or worse
    python eval/long_eval.py --old-reading                 # the old behaviour: summaries read the first chunks only

Every `anchor` in the question set must appear verbatim in its document; a question about text that is
not there is an error, so the set cannot drift away from the documents.
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))
sys.path.insert(0, str(ROOT))
from ci_eval import ATTEMPTS, call_with_timeout  # noqa: E402

DOCS = ROOT / "long_docs" / "files"
QUESTION_TIMEOUT = 240  # a whole-file summary of a long document takes minutes on the free tier
THIRDS = ("first third", "middle third", "last third")


def third(position: float) -> str:
    return THIRDS[min(int(position * 3), 2)]


def load_items(items: list[dict], docs_dir: Path) -> list[dict]:
    """Attach, to every group, how far into its document the anchor is. Raises if an anchor is missing."""
    texts: dict[str, str] = {}
    for item in items:
        for group in item["must_contain"]:
            name = group.get("file") or item["files"][0]
            if name not in texts:
                path = docs_dir / name
                if not path.exists():
                    raise FileNotFoundError(f"{path} not found: run eval/fetch_long_docs.py")
                texts[name] = path.read_text(errors="replace")
            found = texts[name].count(group["anchor"])
            if found != 1:  # one place only, so the position is real (a heading also sits in the table of contents)
                raise ValueError(f"anchor found {found} times in {name}, need exactly 1: {group['anchor']!r}")
            at = texts[name].find(group["anchor"])
            group["position"] = round(at / len(texts[name]), 3)
    return items


def score(item: dict, answer: str, sources: list[str]) -> dict:
    text = answer.lower()
    groups = [
        {"third": third(g["position"]), "passed": any(alt.lower() in text for alt in g["any"]),
         "want": " / ".join(g["any"])}
        for g in item["must_contain"]
    ]
    problems = [f"missing {g['want']} ({g['third']})" for g in groups if not g["passed"]]
    expected = item.get("expect_source")
    if expected and not any(expected in s for s in sources):
        problems.append(f"did not cite {expected}")
    return {"passed": not problems, "problems": problems, "groups": groups}


def rate(passed: int, total: int) -> float | None:
    return round(passed / total, 3) if total else None


def summarise(results: list[dict]) -> dict:
    by_kind: dict[str, list[bool]] = {}
    by_third: dict[str, list[bool]] = {}
    for r in results:
        by_kind.setdefault(r["kind"], []).append(r["passed"])
        for g in r["groups"]:
            by_third.setdefault(f"{r['kind']}: {g['third']}", []).append(g["passed"])
    seconds = sorted(r["seconds"] for r in results)
    return {
        "score": rate(sum(r["passed"] for r in results), len(results)),
        "by_kind": {k: rate(sum(v), len(v)) for k, v in sorted(by_kind.items())},
        "by_position": {k: rate(sum(v), len(v)) for k, v in sorted(by_third.items())},
        "low_confidence": rate(sum(bool(r.get("low_confidence")) for r in results), len(results)),
        "revised": rate(sum(bool(r.get("revised")) for r in results), len(results)),
        "seconds_p50": round(statistics.median(seconds), 1) if seconds else None,
        "seconds_p95": round(seconds[min(len(seconds) - 1, int(len(seconds) * 0.95))], 1) if seconds else None,
    }


def compare(now: dict, before: dict, now_results: list[dict], before_results: list[dict]) -> list[str]:
    lines = []

    def delta(label, a, b):
        if a is None or b is None:
            return
        mark = "  " if abs(a - b) < 0.005 else ("▲ " if a > b else "▼ ")
        lines.append(f"{mark}{label:<34} {b:>6.0%} → {a:>6.0%}")

    delta("overall", now["score"], before["score"])
    for key in sorted(set(now["by_position"]) | set(before["by_position"])):
        delta(key, now["by_position"].get(key), before["by_position"].get(key))
    old = {r["id"]: r["passed"] for r in before_results}
    flips = [(r["id"], old[r["id"]], r["passed"]) for r in now_results if r["id"] in old and old[r["id"]] != r["passed"]]
    lines += [f"   {i}: {'pass → FAIL' if was else 'fail → PASS'}" for i, was, _ in flips]
    return lines


def make_legacy_reader():
    """Put back the old rule, the first 6 chunks of a file for a summary and 4 for a comparison, to measure it."""
    from agents.longdoc import WholeFileReader

    def read(self, chunks, focus, budget):
        n = 4 if getattr(self.chain, "_task", "") == "compare" else 6
        return "\n\n".join(c.page_content for c in chunks[:n]), {"condensed": False}

    WholeFileReader.read = read


def ask(system, item: dict) -> dict:
    kind = item["kind"]
    if kind == "summary":
        return system.ask(item["question"], target_files=item["files"], forced_route="summarize")
    if kind == "compare":
        return system.ask(item["question"], target_files=item["files"], forced_route="compare")
    return system.ask(item["question"])


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--set", default=str(ROOT / "long_eval_set.json"))
    parser.add_argument("--docs", default=str(DOCS))
    parser.add_argument("--out", default="long_eval_results.json")
    parser.add_argument("--baseline", help="a results file from an earlier run to compare against")
    parser.add_argument("--old-reading", action="store_true", help="measure the old first-chunks-only behaviour")
    parser.add_argument("--kind", action="append", choices=["fact", "summary", "compare"])
    parser.add_argument("--min-score", type=float, default=0.0)
    args = parser.parse_args()

    items = load_items(json.loads(Path(args.set).read_text()), Path(args.docs))
    if args.kind:
        items = [i for i in items if i["kind"] in args.kind]
    if args.old_reading:
        make_legacy_reader()

    from graph.workflow import MultiAgentSystem

    tmp = Path(tempfile.mkdtemp(prefix="pagehound-long-eval-"))
    data, storage = tmp / "data", tmp / "storage"
    data.mkdir()
    for name in {f for i in items for f in i["files"]}:
        (data / name).write_bytes((Path(args.docs) / name).read_bytes())
    system = MultiAgentSystem(data_dir=data, storage_dir=storage)
    t0 = time.time()
    system.initialize()
    print(f"indexed {len(list(data.iterdir()))} document(s) in {time.time() - t0:.0f}s", flush=True)

    results = []
    for item in items:
        t0 = time.time()
        out, scored = {}, {"passed": False, "problems": [], "groups": []}
        for attempt in range(1, ATTEMPTS + 1):
            try:
                out = call_with_timeout(lambda: ask(system, item), QUESTION_TIMEOUT)
                scored = score(item, str(out.get("answer", "")), list(out.get("sources", [])))
                break
            except Exception as exc:  # free NIM endpoints throw transient 404/429/5xx
                scored["problems"] = [f"error: {str(exc).splitlines()[0][:120]}"]
                scored["groups"] = [{"third": third(g["position"]), "passed": False, "want": ""} for g in item["must_contain"]]
                if attempt < ATTEMPTS:
                    time.sleep(3 * attempt)
        conf = out.get("confidence")
        results.append({
            "id": item["id"], "kind": item["kind"], "question": item["question"], **scored,
            "seconds": round(time.time() - t0, 1), "confidence": conf,
            "low_confidence": conf is not None and conf < 0.55, "revised": bool(out.get("revised")),
            "answer": str(out.get("answer", ""))[:400],
        })
        print(f"[{'PASS' if scored['passed'] else 'FAIL'}] {item['id']} ({results[-1]['seconds']}s)"
              + ("" if scored["passed"] else f"  -> {'; '.join(scored['problems'])}"), flush=True)

    summary = summarise(results)
    print(f"\nScore {summary['score']:.0%}   latency p50 {summary['seconds_p50']}s, p95 {summary['seconds_p95']}s   "
          f"low confidence {summary['low_confidence']:.0%}   revised {summary['revised']:.0%}")
    for key, value in {**summary["by_kind"], **summary["by_position"]}.items():
        print(f"  {key:<34} {value:.0%}")
    Path(args.out).write_text(json.dumps({"summary": summary, "old_reading": args.old_reading, "results": results}, indent=2))

    if args.baseline:
        before = json.loads(Path(args.baseline).read_text())
        print("\nAgainst the baseline:")
        print("\n".join(compare(summary, before["summary"], results, before["results"])))
    return 0 if (summary["score"] or 0) >= args.min_score else 1


if __name__ == "__main__":
    sys.exit(main())
