"use client";

// Renders one resolved passage in both conformant reading paths (ADR-025/049).
//
// The load-bearing property M6 established and this page must not break: the visual overlay and
// the accessible text mode resolve the **same** anchor id, so neither is a degraded fallback. The
// mode toggle switches presentation only — the anchor, the highlight target and the content are
// identical either way, which is why the toggle is a real control with an accessible name rather
// than a settings preference buried elsewhere.

import { useState } from "react";

import type { ApiPassage } from "../../../src/api/client";
import { PdfCanvas } from "../../../src/reader/PdfCanvas";

export function ReaderClient({ passage }: { passage: ApiPassage }) {
  const [mode, setMode] = useState<"visual" | "text">("text");

  return (
    <>
      <h1>Source passage</h1>

      <p className="status-line">
        Anchor <code>{passage.anchor_id}</code> · {passage.kind} · parse version{" "}
        {passage.parse_version}
      </p>

      <div role="group" aria-label="Reading mode" className="ask-form">
        <button
          type="button"
          onClick={() => setMode("text")}
          aria-pressed={mode === "text"}
          disabled={mode === "text"}
        >
          Text mode
        </button>
        <button
          type="button"
          onClick={() => setMode("visual")}
          aria-pressed={mode === "visual"}
          disabled={mode === "visual"}
        >
          Page image
        </button>
      </div>

      {mode === "text" ? (
        <section className="panel" aria-labelledby="passage-h">
          <h2 id="passage-h">Passage text</h2>
          {/* The cited span, highlighted. Same anchor the overlay targets. */}
          <p id={`anchor-${passage.anchor_id}`}>
            <mark className="anchor-highlight">{passage.text}</mark>
          </p>
        </section>
      ) : (
        <section className="panel" aria-labelledby="page-h">
          <h2 id="page-h">Page image</h2>
          <PdfCanvas
            src={`/api/documents/${encodeURIComponent(passage.manifestation_id)}.pdf`}
            page={1}
            label={`Page image for ${passage.manifestation_id}`}
          />
          {/* The text is available in both modes: a canvas is opaque to assistive technology,
              so the passage is never *only* in the raster. */}
          <p className="status-line">
            Showing the page image. The same passage in text form:{" "}
            <mark className="anchor-highlight">{passage.text}</mark>
          </p>
        </section>
      )}

      <p>
        <a href="/">Back to search</a>
      </p>
    </>
  );
}
