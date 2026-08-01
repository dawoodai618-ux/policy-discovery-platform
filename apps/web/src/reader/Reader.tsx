// The reader hosts BOTH conformant reading paths and a mode toggle between them, sharing
// one `activeAnchorId`. When a citation is clicked in the answer panel, the parent sets
// activeAnchorId and whichever path is showing scroll-highlights the exact passage/cell —
// the same anchor either way (ADR-025/045/049).

import { useState } from "react";

import { AccessibleTextMode } from "./AccessibleTextMode";
import { AnchorHighlightReader } from "./AnchorHighlightReader";
import type { ReaderDocument } from "../document";

export type ReadingMode = "visual" | "accessible";

export interface ReaderProps {
  doc: ReaderDocument;
  activeAnchorId?: string | null;
  defaultMode?: ReadingMode;
}

export function Reader({ doc, activeAnchorId = null, defaultMode = "visual" }: ReaderProps) {
  const [mode, setMode] = useState<ReadingMode>(defaultMode);

  return (
    <section className="reader" aria-label={`Reader: ${doc.title}`}>
      <h2>{doc.title}</h2>
      <div className="reader-modes" role="group" aria-label="Reading mode">
        <button type="button" aria-pressed={mode === "visual"} onClick={() => setMode("visual")}>
          Page view
        </button>
        <button
          type="button"
          aria-pressed={mode === "accessible"}
          onClick={() => setMode("accessible")}
        >
          Accessible text
        </button>
      </div>
      {mode === "visual" ? (
        <AnchorHighlightReader doc={doc} activeAnchorId={activeAnchorId} />
      ) : (
        <AccessibleTextMode doc={doc} activeAnchorId={activeAnchorId} />
      )}
    </section>
  );
}
