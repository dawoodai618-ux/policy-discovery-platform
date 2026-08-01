// Provenance and rights are always visible on every document and result (F6, ADR-025).
// This is a display-only surface: React escapes all interpolated text by default, which is
// the ADR-026 safe-output-handling posture — ingested/AI text is never rendered as markup.

import type { Provenance, Rights } from "../facets";

const visibilityLabel: Record<Rights["visibility"], string> = {
  full_text: "Full text",
  abstract_only: "Abstract only",
  metadata_only: "Metadata only",
};

const channelLabel: Record<Provenance["channel"], string> = {
  open: "Open access",
  licensed: "Licensed",
  tenant_private: "Private to your organisation",
};

export interface ProvenanceRightsProps {
  provenance: Provenance;
  rights: Rights;
}

export function ProvenanceRights({ provenance, rights }: ProvenanceRightsProps) {
  return (
    <section className="provenance-rights" aria-label="Provenance and rights">
      <dl>
        <div>
          <dt>Source</dt>
          <dd>
            <a href={provenance.sourceUrl}>{provenance.organisation}</a>
          </dd>
        </div>
        <div>
          <dt>Access</dt>
          <dd>{channelLabel[provenance.channel]}</dd>
        </div>
        <div>
          <dt>Licence</dt>
          <dd>{rights.licenseId}</dd>
        </div>
        <div>
          <dt>Visibility</dt>
          <dd>{visibilityLabel[rights.visibility]}</dd>
        </div>
        <div>
          <dt>AI generation</dt>
          <dd>{rights.mayGenerateAiDerivative ? "Permitted" : "Not permitted"}</dd>
        </div>
        <div>
          <dt>Redistribution</dt>
          <dd>{rights.redistributionAllowed ? "Permitted" : "Not permitted"}</dd>
        </div>
      </dl>
    </section>
  );
}
