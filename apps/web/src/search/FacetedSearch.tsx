// Faceted search over the taxonomy spine (two levels, ADR-042) plus structural facets, with
// provenance and rights rendered on every result (F6, ADR-025). Filtering is pure
// (applyFacets); this component is the accessible control surface over it.

import { useMemo, useState } from "react";

import {
  applyFacets,
  facetCounts,
  type FacetName,
  type FacetSelection,
  type SearchResult,
} from "../facets";
import { ProvenanceRights } from "../provenance/ProvenanceRights";

export interface FacetedSearchProps {
  results: SearchResult[];
  onOpen?: (documentId: string) => void;
}

const FACETS: { name: FacetName; legend: string }[] = [
  { name: "policyArea", legend: "Policy area" },
  { name: "subArea", legend: "Sub-area" },
  { name: "sourceType", legend: "Source type" },
  { name: "organisation", legend: "Organisation" },
  { name: "region", legend: "Region" },
  { name: "year", legend: "Year" },
  { name: "tenantScope", legend: "Tenant scope" },
];

function FacetGroup({
  name,
  legend,
  results,
  selectedValue,
  onSelect,
}: {
  name: FacetName;
  legend: string;
  results: SearchResult[];
  selectedValue: string | undefined;
  onSelect: (value: string | undefined) => void;
}) {
  const counts = facetCounts(results, name);
  return (
    <fieldset className="facet-group">
      <legend>{legend}</legend>
      <button
        type="button"
        aria-pressed={selectedValue === undefined}
        onClick={() => onSelect(undefined)}
      >
        All
      </button>
      {[...counts.entries()].map(([value, count]) => (
        <button
          key={value}
          type="button"
          aria-pressed={selectedValue === value}
          onClick={() => onSelect(selectedValue === value ? undefined : value)}
        >
          {value} ({count})
        </button>
      ))}
    </fieldset>
  );
}

export function FacetedSearch({ results, onOpen }: FacetedSearchProps) {
  const [selection, setSelection] = useState<FacetSelection>({});
  const filtered = useMemo(() => applyFacets(results, selection), [results, selection]);

  const setFacet = (name: FacetName, value: string | undefined) =>
    setSelection((prev) => {
      const next = { ...prev };
      if (value === undefined) {
        delete next[name];
      } else if (name === "year") {
        next.year = Number(value);
      } else {
        next[name] = value;
      }
      return next;
    });

  const selectedString = (name: FacetName): string | undefined => {
    const v = selection[name];
    return v === undefined ? undefined : String(v);
  };

  return (
    <div className="faceted-search">
      <form className="facets" aria-label="Filters">
        {FACETS.map((f) => (
          <FacetGroup
            key={f.name}
            name={f.name}
            legend={f.legend}
            results={results}
            selectedValue={selectedString(f.name)}
            onSelect={(value) => setFacet(f.name, value)}
          />
        ))}
      </form>
      <section aria-label="Results">
        <p role="status">{filtered.length} results</p>
        <ul className="results">
          {filtered.map((r) => (
            <li key={r.documentId} className="result">
              <h3>
                {onOpen !== undefined ? (
                  <button type="button" onClick={() => onOpen(r.documentId)}>
                    {r.title}
                  </button>
                ) : (
                  r.title
                )}
              </h3>
              <p className="taxonomy">
                {r.policyArea} · {r.subArea}
              </p>
              <ProvenanceRights provenance={r.provenance} rights={r.rights} />
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
