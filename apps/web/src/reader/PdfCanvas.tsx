// The PDF.js raster render the anchor overlay sits on top of (ADR-025/056).
//
// M6 shipped the overlay geometry and highlight state as real logic with the canvas itself left a
// placeholder, which is why the ACR could only be an internal draft: WCAG criteria that depend on
// rendered geometry — focus-not-obscured, target-size, contrast against the page — cannot be
// evaluated against a box that paints nothing. This component paints it.
//
// Two properties matter for the guarantees around it:
//
//  * **The canvas is presentational.** Every citation target, label and interactive control lives
//    in the overlay DOM, not in the raster. A canvas is opaque to assistive technology, so if the
//    highlight only existed here the accessible text mode would be a degraded path rather than an
//    equal one (ADR-049). The canvas carries `aria-hidden`, and the accessible name for the page
//    lives on the container.
//  * **Geometry is normalised, not pixel-based.** Passage boxes are 0..1 fractions of page size
//    (`BBox`), so the overlay and the raster agree at any zoom or device-pixel-ratio without a
//    second coordinate system to keep in sync.
//
// PDF.js is loaded dynamically so this module can be imported in jsdom (and on the server) without
// pulling a browser-only worker into the bundle graph.

import { useEffect, useRef, useState } from "react";

export interface PdfCanvasProps {
  /** URL of the PDF to render. */
  src: string;
  /** 1-based page number, matching `BBox.page`. */
  page: number;
  /** Rendered width in CSS pixels; height follows the page aspect ratio. */
  width?: number;
  /** Accessible description of the page for the container element. */
  label?: string;
}

type RenderState = "idle" | "loading" | "ready" | "unavailable";

export function PdfCanvas({ src, page, width = 800, label }: PdfCanvasProps) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const [state, setState] = useState<RenderState>("idle");

  useEffect(() => {
    let cancelled = false;
    const canvas = canvasRef.current;
    if (!canvas) return;

    async function render() {
      setState("loading");
      try {
        // Dynamic import: absent in jsdom, present in the browser bundle.
        const pdfjs = await import("pdfjs-dist");
        pdfjs.GlobalWorkerOptions.workerSrc = new URL(
          "pdfjs-dist/build/pdf.worker.min.mjs",
          import.meta.url,
        ).toString();

        const doc = await pdfjs.getDocument(src).promise;
        const pdfPage = await doc.getPage(page);
        if (cancelled || !canvas) return;

        const unscaled = pdfPage.getViewport({ scale: 1 });
        // Render at device resolution and scale back down with CSS, or the raster is blurry on a
        // HiDPI display — a legibility problem, and therefore a WCAG one.
        const ratio = typeof window !== "undefined" ? (window.devicePixelRatio ?? 1) : 1;
        const scale = width / unscaled.width;
        const viewport = pdfPage.getViewport({ scale: scale * ratio });

        canvas.width = Math.floor(viewport.width);
        canvas.height = Math.floor(viewport.height);
        canvas.style.width = `${width}px`;
        canvas.style.height = `${Math.floor(viewport.height / ratio)}px`;

        const context = canvas.getContext("2d");
        if (!context) {
          setState("unavailable");
          return;
        }
        // pdfjs-dist v4 takes the 2D context; the `canvas` field is a v5 addition. Passing it
        // here type-errors rather than being ignored, which is the build catching a version skew.
        await pdfPage.render({ canvasContext: context, viewport }).promise;
        if (!cancelled) setState("ready");
      } catch {
        // No PDF.js, no network, or an unrenderable file. The accessible text mode resolves the
        // same anchors, so this is a missing *rendition*, never missing content.
        if (!cancelled) setState("unavailable");
      }
    }

    void render();
    return () => {
      cancelled = true;
    };
  }, [src, page, width]);

  return (
    <div
      className="pdf-canvas"
      data-state={state}
      role="img"
      aria-label={label ?? `Page ${page}`}
      style={{ position: "relative", width }}
    >
      {/* aria-hidden: the canvas is a picture of the text, not the text. Assistive technology
          reads the overlay and the accessible text mode, which carry the real content. */}
      <canvas ref={canvasRef} aria-hidden="true" data-testid="pdf-canvas" />
      {state === "unavailable" && (
        <p role="status" className="pdf-canvas__fallback">
          The page image could not be displayed. Switch to text mode to read this document — it
          contains the same passages and the same citation links.
        </p>
      )}
    </div>
  );
}
