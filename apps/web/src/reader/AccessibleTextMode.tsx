// The accessible reading path (ADR-049(b)): a reflowed, semantically structured rendering
// of the same passages, where every ADR-010 anchor is exposed as a stable, programmatically
// navigable DOM landmark rather than pixel geometry. It resolves the *same* anchor ids as
// the visual overlay (AnchorHighlightReader) — neither is a degraded fallback.

import { useEffect, useRef } from "react";

import { anchorId } from "../anchor";
import {
  cellAnchorId,
  landmarkIdFor,
  resolveAnchor,
  type ReaderCell,
  type ReaderDocument,
  type ReaderPassage,
} from "../document";

export interface AccessibleTextModeProps {
  doc: ReaderDocument;
  activeAnchorId: string | null;
}

interface ActiveState {
  passageId: string;
  cell: { row: number; col: number } | null;
}

function renderTableRows(passage: ReaderPassage, cells: ReaderCell[], active: ActiveState | null) {
  const passageId = passage.id;
  const rows = [...new Set(cells.map((c) => c.row))].sort((a, b) => a - b);
  return rows.map((row) => (
    <tr key={row}>
      {cells
        .filter((c) => c.row === row)
        .sort((a, b) => a.col - b.col)
        .map((cell) => {
          const cellId = cellAnchorId(passage, cell.row, cell.col);
          const isActive =
            active?.passageId === passageId &&
            active.cell?.row === cell.row &&
            active.cell.col === cell.col;
          const commonProps = {
            id: landmarkIdFor(cellId),
            "aria-current": isActive ? ("location" as const) : undefined,
            className: isActive ? "cell active" : "cell",
          };
          return cell.isHeader ? (
            <th key={cell.col} scope={cell.row === 0 ? "col" : "row"} {...commonProps}>
              {cell.text}
            </th>
          ) : (
            <td key={cell.col} {...commonProps}>
              {cell.text}
            </td>
          );
        })}
    </tr>
  ));
}

export function AccessibleTextMode({ doc, activeAnchorId }: AccessibleTextModeProps) {
  const resolved = activeAnchorId !== null ? resolveAnchor(doc, activeAnchorId) : null;
  const active: ActiveState | null =
    resolved !== null ? { passageId: resolved.passageId, cell: resolved.cell } : null;

  const containerRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (activeAnchorId === null) return;
    const el = containerRef.current?.querySelector(`#${CSS.escape(landmarkIdFor(activeAnchorId))}`);
    if (el instanceof HTMLElement) el.scrollIntoView();
  }, [activeAnchorId]);

  return (
    <div ref={containerRef} className="reader-accessible">
      {doc.passages.map((passage) => {
        const baseId = anchorId(passage.anchor);
        const isActivePassage = active?.passageId === passage.id && active.cell === null;
        const className = isActivePassage ? "passage active" : "passage";
        const ariaCurrent = isActivePassage ? ("location" as const) : undefined;

        if (passage.kind === "table" && passage.cells !== undefined) {
          return (
            <table key={passage.id} className={className}>
              <caption id={landmarkIdFor(baseId)} aria-current={ariaCurrent}>
                {passage.text}
              </caption>
              <tbody>{renderTableRows(passage, passage.cells, active)}</tbody>
            </table>
          );
        }

        if (passage.kind === "section") {
          return (
            <h3
              key={passage.id}
              id={landmarkIdFor(baseId)}
              className={className}
              aria-current={ariaCurrent}
            >
              {passage.text}
            </h3>
          );
        }

        return (
          <p
            key={passage.id}
            id={landmarkIdFor(baseId)}
            className={className}
            aria-current={ariaCurrent}
          >
            {passage.text}
          </p>
        );
      })}
    </div>
  );
}
