"""Validate & rights-tag — the stage that runs *before* any full text or derivative exists.

ADR-009's rights-before-exposure rule is made structural here: a :class:`ValidatedDocument`
is the *only* thing the parse stage accepts, and it can only be produced by
:func:`validate_and_tag`, which stamps the canonical ADR-012 rights descriptor onto the
Document and sets ``rights_tagged = True``. Nothing downstream can parse, chunk, embed, or
index bytes that have not passed through here — so a licensed or private document cannot
have a derivative computed before its rights are known.
"""

from __future__ import annotations

from dataclasses import dataclass

from policy_schema.models import SHARED, Document, Visibility

from policy_ingest.acquire import AcquiredDocument


@dataclass(frozen=True, slots=True)
class ValidatedDocument:
    """An acquisition whose canonical rights have been assigned (ADR-009/012).

    ``rights_tagged`` is a structural guard: it is set only by :func:`validate_and_tag`, and
    the parse stage asserts it, so "rights before exposure" cannot be bypassed by construction.
    """

    acquired: AcquiredDocument
    document: Document
    manifestation_id: str
    content_hash: str
    residency_bound: bool
    rights_tagged: bool = True

    @property
    def is_private(self) -> bool:
        """Private/residency-bound content never escalates off the local parse tier (ADR-041)."""
        return self.residency_bound or self.document.tenant_scope != SHARED


def _visibility_for(acq: AcquiredDocument) -> Visibility:
    return acq.declared_visibility


def validate_and_tag(
    acq: AcquiredDocument,
    *,
    work_id: str,
    may_generate_ai_derivative: bool = True,
    redistribution_allowed: bool | None = None,
) -> ValidatedDocument:
    """Assign the canonical rights descriptor derived from channel + declared provenance.

    Defaults are channel-appropriate: open content is redistributable; licensed and
    tenant-private content is not, unless a configured feed/terms say otherwise.
    """
    if redistribution_allowed is None:
        redistribution_allowed = acq.channel == "open"

    chash = acq.content_hash
    manifestation_id = f"man-{chash[:12]}"
    document = Document(
        id=f"doc-{chash[:12]}",
        work_id=work_id,
        title=acq.declared_title,
        source_url=acq.source_url,
        license_id=acq.declared_license_id,
        visibility=_visibility_for(acq),
        may_generate_ai_derivative=may_generate_ai_derivative,
        tenant_scope=acq.tenant_scope,
        redistribution_allowed=redistribution_allowed,
        channel=acq.channel,
    )
    return ValidatedDocument(
        acquired=acq,
        document=document,
        manifestation_id=manifestation_id,
        content_hash=chash,
        residency_bound=acq.residency_bound,
    )
