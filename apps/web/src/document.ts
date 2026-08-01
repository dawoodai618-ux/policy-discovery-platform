// The reader document model and the load-bearing property of M6: a citation anchor
// resolves to the *same* passage (and, for a table, the same cell) in **both** conformant
// reading paths — the PDF.js coordinate overlay and the accessible reflowed text mode
// (ADR-025/045/049). Neither path is a degraded fallback; they resolve one anchor id.

import { anchorId, isCellAnchor, type Anchor, type PassageKind } from "./anchor";

/** A normalised bounding box on a page (0..1 of page width/height) for the overlay. */
export interface BBox {
  page: number;
  x: number;
  y: number;
  width: number;
  height: number;
}

/** One grid cell of a table Passage, retaining its original (row, col) (ADR-045). */
export interface ReaderCell {
  row: number;
  col: number;
  text: string;
  isHeader: boolean;
  bbox: BBox;
}

/** A rendered passage: text + anchor + the geometry each reading path needs. */
export interface ReaderPassage {
  id: string;
  kind: PassageKind;
  text: string;
  anchor: Anchor;
  parentId: string | null;
  bbox: BBox;
  cells?: ReaderCell[];
}

export interface ReaderDocument {
  documentId: string;
  title: string;
  passages: ReaderPassage[];
}

// Shared DOM-id helpers. The reader components and the tests all derive element ids from
// these, so "the visual overlay and the accessible text mode target the same anchor" is a
// single fact about one string, not two implementations that might drift.
const slug = (id: string): string => id.replace(/[^a-zA-Z0-9]+/g, "-");

/** DOM id of the accessible-text-mode landmark for an anchor id. */
export function landmarkIdFor(id: string): string {
  return `anchor-${slug(id)}`;
}

/** DOM id of the visual-overlay highlight region for an anchor id. */
export function overlayIdFor(id: string): string {
  return `overlay-${slug(id)}`;
}

/** The table id a passage's cells belong to — its anchor's tableId, else the passage id. */
export function tableIdOf(passage: ReaderPassage): string {
  return passage.anchor.tableId ?? passage.id;
}

/**
 * The cell anchor id for `(row, col)` of a table passage — the table passage's base anchor
 * extended with `(tableId, row, col)`. Both reading paths and the index derive cell ids
 * from this one function, so the visual overlay and the accessible landmark can never drift.
 */
export function cellAnchorId(passage: ReaderPassage, row: number, col: number): string {
  return anchorId({ ...passage.anchor, tableId: tableIdOf(passage), row, col });
}

export interface ResolvedTarget {
  passageId: string;
  cell: { row: number; col: number } | null;
}

export interface ResolvedAnchor {
  anchorId: string;
  passageId: string;
  cell: { row: number; col: number } | null;
  /** The overlay region + geometry the visual path highlights. */
  visual: { overlayId: string; bbox: BBox };
  /** The reflowed landmark the accessible path moves focus/highlight to. */
  accessible: { landmarkId: string; text: string };
}

interface IndexEntry {
  passage: ReaderPassage;
  cell: ReaderCell | null;
}

/**
 * Index every resolvable anchor id in a document to its passage (and cell). A table
 * Passage contributes both its whole-table anchor and one cell anchor per cell — the cell
 * anchor id is the table passage's base anchor extended with `(tableId, row, col)`, which
 * is exactly how the Python side mints a cell citation.
 */
export function buildAnchorIndex(doc: ReaderDocument): Map<string, IndexEntry> {
  const index = new Map<string, IndexEntry>();
  for (const passage of doc.passages) {
    index.set(anchorId(passage.anchor), { passage, cell: null });
    if (passage.cells === undefined) {
      continue;
    }
    for (const cell of passage.cells) {
      index.set(cellAnchorId(passage, cell.row, cell.col), { passage, cell });
    }
  }
  return index;
}

/**
 * Resolve a citation anchor id against a document, producing the target for *both*
 * reading paths at once. Returns null for an id no passage (or cell) carries — a
 * fabricated or stale citation fails closed rather than highlighting the wrong span.
 */
export function resolveAnchor(
  doc: ReaderDocument,
  id: string,
  index = buildAnchorIndex(doc),
): ResolvedAnchor | null {
  const entry = index.get(id);
  if (entry === undefined) {
    return null;
  }
  const { passage, cell } = entry;
  const bbox = cell?.bbox ?? passage.bbox;
  const text = cell?.text ?? passage.text;
  return {
    anchorId: id,
    passageId: passage.id,
    cell: cell !== null ? { row: cell.row, col: cell.col } : null,
    visual: { overlayId: overlayIdFor(id), bbox },
    accessible: { landmarkId: landmarkIdFor(id), text },
  };
}

export { anchorId, isCellAnchor };
