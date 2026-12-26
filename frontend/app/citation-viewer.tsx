"use client";

// Shows the page an answer cites, with the retrieved passage highlighted on it.
import { useEffect, useRef, useState } from "react";
import { fetchFile } from "./api-client";

export interface Citation {
  file: string;
  page: number | null;
  passages: string[];
}

type Box = { left: number; top: number; width: number; height: number };

// Extracted passages are Markdown and re-wrapped, so compare letters and digits only.
const squash = (s: string) => s.normalize("NFKC").toLowerCase().replace(/[^\p{L}\p{N}]+/gu, "");

export default function CitationViewer({ citation, onClose }: { citation: Citation; onClose: () => void }) {
  const { file, page, passages } = citation;
  const isPdf = file.toLowerCase().endsWith(".pdf");
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const closeRef = useRef<HTMLButtonElement>(null);
  const [boxes, setBoxes] = useState<Box[]>([]);
  const [status, setStatus] = useState(isPdf ? "Opening the page…" : "");

  useEffect(() => {
    const before = document.activeElement as HTMLElement | null;
    closeRef.current?.focus();
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("keydown", onKey);
      before?.focus();
    };
  }, [onClose]);

  useEffect(() => {
    if (!isPdf) return;
    let cancelled = false;
    let close = () => {};

    (async () => {
      // the legacy build also runs in browsers a few years old
      const pdfjs = await import("pdfjs-dist/legacy/build/pdf.mjs");
      pdfjs.GlobalWorkerOptions.workerSrc = new URL("pdfjs-dist/legacy/build/pdf.worker.min.mjs", import.meta.url).toString();
      const task = pdfjs.getDocument({ data: await fetchFile(file) });
      close = () => void task.destroy();
      const pdf = await task.promise;
      const pdfPage = await pdf.getPage(Math.min(Math.max(page ?? 1, 1), pdf.numPages));
      const canvas = canvasRef.current;
      if (cancelled || !canvas) return;

      const viewport = pdfPage.getViewport({ scale: 2 });
      canvas.width = viewport.width;
      canvas.height = viewport.height;
      await pdfPage.render({ canvas, viewport }).promise;

      const wanted = squash(passages.join(" "));
      const items = (await pdfPage.getTextContent()).items.filter((i) => "str" in i && squash(i.str) !== "");
      const hits = items.map((i) => "str" in i && squash(i.str).length >= 4 && wanted.includes(squash(i.str)));
      const found: Box[] = [];
      items.forEach((item, n) => {
        // a short piece between two matched ones belongs to the same passage
        const hit = hits[n] || (hits[n - 1] && hits[n + 1] && "str" in item && wanted.includes(squash(item.str)));
        if (!hit || !("transform" in item)) return;
        const [, , c, d, x, y] = item.transform;
        const height = Math.hypot(c, d);
        const [x1, y1] = viewport.convertToViewportPoint(x, y - height * 0.2);
        const [x2, y2] = viewport.convertToViewportPoint(x + item.width, y + height);
        found.push({
          left: (Math.min(x1, x2) / viewport.width) * 100,
          top: (Math.min(y1, y2) / viewport.height) * 100,
          width: (Math.abs(x2 - x1) / viewport.width) * 100,
          height: (Math.abs(y2 - y1) / viewport.height) * 100,
        });
      });
      if (cancelled) return;
      setBoxes(found);
      setStatus(found.length || !passages.length ? "" : "The passage could not be located on this page.");
    })().catch(() => {
      if (!cancelled) setStatus("Could not open this file.");
    });

    return () => {
      cancelled = true;
      close();
    };
  }, [file, page, passages, isPdf]);

  useEffect(() => {
    document.querySelector("[data-highlight]")?.scrollIntoView({ block: "center" });
  }, [boxes]);

  return (
    <div className="fixed inset-0 z-40 flex items-center justify-center bg-black/60 p-2 sm:p-6" onClick={onClose}>
      <div
        role="dialog"
        aria-modal="true"
        aria-label={`Source: ${file}`}
        onClick={(e) => e.stopPropagation()}
        className="flex max-h-full w-full max-w-3xl flex-col overflow-hidden rounded-2xl border border-[var(--surface-border)] bg-[var(--surface)] shadow-2xl"
      >
        <div className="flex items-center justify-between gap-3 border-b border-[var(--surface-border)] px-4 py-3">
          <p className="min-w-0 truncate text-sm font-semibold text-[var(--foreground)]">
            {file}
            {page != null && isPdf ? ` · page ${page}` : ""}
          </p>
          <button ref={closeRef} onClick={onClose} aria-label="Close" className="rounded-lg px-2 py-1 text-zinc-400 hover:text-indigo-500">
            ✕
          </button>
        </div>
        <div className="min-h-0 overflow-auto p-3">
          {status && <p role="status" className="mb-2 text-xs text-zinc-500">{status}</p>}
          {isPdf ? (
            <div className="relative bg-white">
              <canvas ref={canvasRef} className="block h-auto w-full" />
              {boxes.map((box, i) => (
                <span
                  key={i}
                  data-highlight
                  className="absolute bg-yellow-300/50 mix-blend-multiply"
                  style={{ left: `${box.left}%`, top: `${box.top}%`, width: `${box.width}%`, height: `${box.height}%` }}
                />
              ))}
            </div>
          ) : passages.length ? (
            passages.map((p, i) => (
              <p key={i} data-highlight className="mb-3 whitespace-pre-wrap rounded-lg bg-yellow-100 p-3 text-sm text-zinc-900">
                {p}
              </p>
            ))
          ) : (
            <p className="text-sm text-zinc-500">This answer came without the passage text, so there is nothing to show.</p>
          )}
        </div>
      </div>
    </div>
  );
}
