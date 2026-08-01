// The web mirror of packages/schema policy_schema.models.Anchor (ADR-010/036/045).
//
// An anchor is the single key shared by the lexical index, the vector index, the reader
// UI and the citation-validity check — it is what makes a citation *verifiable* rather
// than *asserted*. The reader must produce and parse the exact same `anchor_id` string the
// Python side emits, so a citation minted by generation resolves here byte-for-byte.

export type PassageKind = "section" | "paragraph" | "sentence" | "table";

export interface Anchor {
  manifestationId: string;
  parseVersion: number;
  page: number;
  charStart: number;
  charEnd: number;
  sectionPath: string;
  // Table-cell coordinates (ADR-045); null for every non-table location.
  tableId: string | null;
  row: number | null;
  col: number | null;
}

/** True when this anchor addresses a single table cell (ADR-045). */
export function isCellAnchor(a: Pick<Anchor, "tableId" | "row" | "col">): boolean {
  return a.tableId !== null && a.row !== null && a.col !== null;
}

/**
 * Serialise to the canonical `anchor_id`. A true cell anchor (all of tableId/row/col set)
 * is byte-identical to Python's Anchor.anchor_id: `{mid}:v{pv}:p{page}:{start}-{end}:t{t}:r{r}:c{c}`
 * — the form generation actually mints and cites. A whole-table anchor (tableId set, row/col
 * null) canonicalises to `…:t{t}` with no `:r:c`, rather than Python's degenerate `:rNone:cNone`;
 * that form is never a citation target, so parity holds where it matters.
 */
export function anchorId(a: Anchor): string {
  let base = `${a.manifestationId}:v${a.parseVersion}:p${a.page}:${a.charStart}-${a.charEnd}`;
  if (a.tableId !== null) {
    base += `:t${a.tableId}`;
    if (a.row !== null && a.col !== null) {
      base += `:r${a.row}:c${a.col}`;
    }
  }
  return base;
}

const ANCHOR_ID_RE =
  /^(?<mid>.+):v(?<pv>\d+):p(?<page>\d+):(?<start>\d+)-(?<end>\d+)(?::t(?<tid>[^:]+)(?::r(?<row>\d+):c(?<col>\d+))?)?$/;

/**
 * The id-encoded fields of an `anchor_id` (everything except `sectionPath`, which the id
 * does not carry). Returns null for a string that is not a well-formed anchor id, so a
 * malformed or fabricated citation target fails closed rather than resolving to garbage.
 */
export function parseAnchorId(id: string): Omit<Anchor, "sectionPath"> | null {
  const m = ANCHOR_ID_RE.exec(id);
  if (m?.groups === undefined) {
    return null;
  }
  const g = m.groups;
  const hasCell = g.row !== undefined;
  return {
    manifestationId: g.mid,
    parseVersion: Number(g.pv),
    page: Number(g.page),
    charStart: Number(g.start),
    charEnd: Number(g.end),
    tableId: g.tid ?? null,
    row: hasCell ? Number(g.row) : null,
    col: hasCell ? Number(g.col) : null,
  };
}
