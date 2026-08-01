// Shared, open-content-only fixtures for the reader/search tests. The document mirrors a
// tiny policy paper with one section, two paragraphs, and a fiscal table whose single cell
// carries the meaning-bearing headers (country · indicator · year) around the digits — the
// exact case ADR-045 exists to keep citable.

import type { Anchor } from "../anchor";
import type { BBox, ReaderDocument } from "../document";
import type { SearchResult } from "../facets";

const bbox = (page: number, y: number): BBox => ({ page, x: 0.1, y, width: 0.8, height: 0.05 });

const anchor = (over: Partial<Anchor>): Anchor => ({
  manifestationId: "m1",
  parseVersion: 1,
  page: 1,
  charStart: 0,
  charEnd: 0,
  sectionPath: "1",
  tableId: null,
  row: null,
  col: null,
  ...over,
});

export const sampleDocument: ReaderDocument = {
  documentId: "doc-1",
  title: "Fiscal Outlook 2023",
  passages: [
    {
      id: "sec-1",
      kind: "section",
      text: "1. Fiscal position",
      anchor: anchor({ charStart: 0, charEnd: 20, sectionPath: "1" }),
      parentId: null,
      bbox: bbox(1, 0.1),
    },
    {
      id: "par-1",
      kind: "paragraph",
      text: "The fiscal deficit widened over the review period.",
      anchor: anchor({ charStart: 21, charEnd: 71, sectionPath: "1" }),
      parentId: "sec-1",
      bbox: bbox(1, 0.2),
    },
    {
      id: "par-2",
      kind: "paragraph",
      text: "Revenue growth lagged expenditure across all provinces.",
      anchor: anchor({ charStart: 72, charEnd: 127, sectionPath: "1" }),
      parentId: "sec-1",
      bbox: bbox(1, 0.3),
    },
    {
      id: "tbl-1",
      kind: "table",
      text: "Table 1. Fiscal deficit (% of GDP)",
      anchor: anchor({ page: 2, charStart: 0, charEnd: 34, sectionPath: "2", tableId: "T1" }),
      parentId: null,
      bbox: bbox(2, 0.2),
      cells: [
        { row: 0, col: 0, text: "Country", isHeader: true, bbox: bbox(2, 0.21) },
        { row: 0, col: 1, text: "2023 (% of GDP)", isHeader: true, bbox: bbox(2, 0.22) },
        { row: 1, col: 0, text: "Pakistan", isHeader: false, bbox: bbox(2, 0.23) },
        { row: 1, col: 1, text: "5.2", isHeader: false, bbox: bbox(2, 0.24) },
      ],
    },
  ],
};

export const sampleResults: SearchResult[] = [
  {
    documentId: "doc-1",
    title: "Fiscal Outlook 2023",
    policyArea: "Economic policy",
    subArea: "Public finance",
    sourceType: "Report",
    region: "Pakistan",
    year: 2023,
    provenance: {
      sourceUrl: "https://example.org/fiscal-2023",
      channel: "open",
      organisation: "IMF",
    },
    rights: {
      tenantScope: "shared",
      licenseId: "cc-by-4.0",
      visibility: "full_text",
      mayGenerateAiDerivative: true,
      redistributionAllowed: true,
    },
  },
  {
    documentId: "doc-2",
    title: "Health Financing Review",
    policyArea: "Health policy",
    subArea: "Health financing",
    sourceType: "Working paper",
    region: "Pakistan",
    year: 2022,
    provenance: {
      sourceUrl: "https://example.org/health-2022",
      channel: "open",
      organisation: "WHO",
    },
    rights: {
      tenantScope: "shared",
      licenseId: "cc-by-4.0",
      visibility: "abstract_only",
      mayGenerateAiDerivative: false,
      redistributionAllowed: false,
    },
  },
  {
    documentId: "doc-3",
    title: "Education Spending Brief",
    policyArea: "Economic policy",
    subArea: "Public finance",
    sourceType: "Brief",
    region: "Punjab",
    year: 2023,
    provenance: {
      sourceUrl: "https://example.org/education-2023",
      channel: "open",
      organisation: "IMF",
    },
    rights: {
      tenantScope: "shared",
      licenseId: "cc-by-4.0",
      visibility: "full_text",
      mayGenerateAiDerivative: true,
      redistributionAllowed: true,
    },
  },
];
