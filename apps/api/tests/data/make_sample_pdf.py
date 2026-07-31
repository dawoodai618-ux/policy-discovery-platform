"""Generate the M1 sample policy PDF (reproducible fixture).

Open synthetic content — no licensed text (IMPLEMENTATION_PLAN M1 open-content rule).
Each page carries one distinct, clearly citable fact so retrieval has to discriminate;
one page is deliberately fact-free so an unanswerable query has nowhere to ground.

    uv run python apps/api/tests/data/make_sample_pdf.py
"""

from __future__ import annotations

from pathlib import Path

PAGES: list[str] = [
    "Climate Policy Brief: National Emissions Pathways\n\n"
    "The panel recommends a national greenhouse gas emissions reduction target of "
    "45 percent below 2010 levels by the year 2030. This target is described as the "
    "minimum consistent with the country's fair share of global mitigation.",
    "Renewable electricity generation should reach 60 percent of total supply by 2030 "
    "under the recommended pathway. Grid storage capacity must expand accordingly to "
    "maintain reliability during the transition.",
    "A carbon price of 50 dollars per tonne of carbon dioxide is proposed for 2025, "
    "rising by 5 dollars per tonne each year through 2035. Revenues are earmarked for "
    "household rebates and clean-industry investment.",
    "The transport sector accounts for 24 percent of national emissions and is the "
    "fastest-growing source. Electrification of light vehicles is identified as the "
    "priority intervention this decade.",
    "Building energy codes should require net-zero-ready construction for all new "
    "residential buildings from 2028 onwards, with retrofit incentives for the existing "
    "housing stock.",
    "This brief synthesizes submissions from stakeholders across government, industry, "
    "and civil society. It does not constitute binding government policy.",
]

OUTPUT = Path(__file__).with_name("sample_policy_brief.pdf")


def build(output: Path = OUTPUT) -> Path:
    from fpdf import FPDF

    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    for page_text in PAGES:
        pdf.add_page()
        pdf.set_font("Helvetica", size=13)
        pdf.multi_cell(0, 9, page_text)
    pdf.output(str(output))
    return output


if __name__ == "__main__":
    path = build()
    print(f"wrote {path}")
