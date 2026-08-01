// Faceted search over the taxonomy spine (two levels, ADR-042) plus the structural facets
// P2 models — source type, organisation, region, date, tenant scope. Provenance and rights
// are NOT facets: they are always visible on every document and result (F6), so they live on
// the result and are rendered unconditionally, never filtered away.

export type Visibility = "full_text" | "abstract_only" | "metadata_only";
export type Channel = "open" | "licensed" | "tenant_private";

/** The web mirror of the Rights descriptor (ADR-003/012) — always displayed (F6). */
export interface Rights {
  tenantScope: string;
  licenseId: string;
  visibility: Visibility;
  mayGenerateAiDerivative: boolean;
  redistributionAllowed: boolean;
}

/** Where a document came from — always displayed alongside rights (F6). */
export interface Provenance {
  sourceUrl: string;
  channel: Channel;
  organisation: string;
}

export interface SearchResult {
  documentId: string;
  title: string;
  // Taxonomy spine — two levels at MVP (ADR-042).
  policyArea: string;
  subArea: string;
  // Structural facets.
  sourceType: string;
  region: string;
  year: number;
  provenance: Provenance;
  rights: Rights;
}

/** The facet dimensions a user can filter on. `tenantScope` reads off rights. */
export interface FacetSelection {
  policyArea?: string;
  subArea?: string;
  sourceType?: string;
  organisation?: string;
  region?: string;
  year?: number;
  tenantScope?: string;
}

const matches = (result: SearchResult, sel: FacetSelection): boolean => {
  if (sel.policyArea !== undefined && result.policyArea !== sel.policyArea) return false;
  if (sel.subArea !== undefined && result.subArea !== sel.subArea) return false;
  if (sel.sourceType !== undefined && result.sourceType !== sel.sourceType) return false;
  if (sel.organisation !== undefined && result.provenance.organisation !== sel.organisation)
    return false;
  if (sel.region !== undefined && result.region !== sel.region) return false;
  if (sel.year !== undefined && result.year !== sel.year) return false;
  if (sel.tenantScope !== undefined && result.rights.tenantScope !== sel.tenantScope) return false;
  return true;
};

/** Filter results by the current facet selection. Empty selection returns all results. */
export function applyFacets(results: SearchResult[], selection: FacetSelection): SearchResult[] {
  return results.filter((r) => matches(r, selection));
}

export type FacetName =
  "policyArea" | "subArea" | "sourceType" | "organisation" | "region" | "year" | "tenantScope";

const valueOf = (result: SearchResult, facet: FacetName): string => {
  switch (facet) {
    case "policyArea":
      return result.policyArea;
    case "subArea":
      return result.subArea;
    case "sourceType":
      return result.sourceType;
    case "organisation":
      return result.provenance.organisation;
    case "region":
      return result.region;
    case "year":
      return String(result.year);
    case "tenantScope":
      return result.rights.tenantScope;
  }
};

/** Count of results per value for a facet, best for rendering selectable facet options. */
export function facetCounts(results: SearchResult[], facet: FacetName): Map<string, number> {
  const counts = new Map<string, number>();
  for (const r of results) {
    const v = valueOf(r, facet);
    counts.set(v, (counts.get(v) ?? 0) + 1);
  }
  return counts;
}
