// The visual reading path (ADR-025): a coordinate overlay that renders each ADR-010 anchor
// as a positioned highlight region over the page, down to a single table cell (ADR-045).
//
// The PDF.js canvas that paints the page image is a seam this milestone (ADR-056) — here the
// page is a placeholder surface and the load-bearing part, the anchor→region geometry and the
// scroll-to-highlight on citation click, is real and resolves the SAME anchor ids the
// accessible text mode does.

import { useEffect, useMemo, useRef } from "react";

import { buildAnchorIndex, overlayIdFor, type BBox, type ReaderDocument } from "../document";

export interface AnchorHighlightReaderProps {
  doc: ReaderDocument;
  activeAnchorId: string | null;
}

interface Region {
  anchorId: string;
  overlayId: string;
  text: string;
  bbox: BBox;
}

const regionStyle = (bbox: BBox): React.CSSProperties => ({
  position: "absolute",
  left: `${bbox.x * 100}%`,
  top: `${bbox.y * 100}%`,
  width: `${bbox.width * 100}%`,
  height: `${bbox.height * 100}%`,
});

export function AnchorHighlightReader({ doc, activeAnchorId }: AnchorHighlightReaderProps) {
  const regions = useMemo<Region[]>(() => {
    const index = buildAnchorIndex(doc);
    return [...index.entries()].map(([id, { passage, cell }]) => ({
      anchorId: id,
      overlayId: overlayIdFor(id),
      text: cell?.text ?? passage.text,
      bbox: cell?.bbox ?? passage.bbox,
    }));
  }, [doc]);

  const pages = useMemo(
    () => [...new Set(regions.map((r) => r.bbox.page))].sort((a, b) => a - b),
    [regions],
  );

  const containerRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (activeAnchorId === null) return;
    const el = containerRef.current?.querySelector(`#${CSS.escape(overlayIdFor(activeAnchorId))}`);
    if (el instanceof HTMLElement) el.scrollIntoView();
  }, [activeAnchorId]);

  return (
    <div ref={containerRef} className="reader-visual" aria-label={`${doc.title} (page view)`}>
      {pages.map((page) => (
        <div key={page} className="page" data-page={page} style={{ position: "relative" }}>
          {/* The rendered PDF page image is painted here by PDF.js in the app (a seam). */}
          <div className="page-canvas" aria-hidden="true" />
          {regions
            .filter((r) => r.bbox.page === page)
            .map((r) => {
              const isActive = r.anchorId === activeAnchorId;
              return (
                <mark
                  key={r.overlayId}
                  id={r.overlayId}
                  className={isActive ? "highlight active" : "highlight"}
                  style={regionStyle(r.bbox)}
                  aria-current={isActive ? "location" : undefined}
                >
                  {r.text}
                </mark>
              );
            })}
        </div>
      ))}
    </div>
  );
}
