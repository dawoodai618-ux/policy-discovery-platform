"""Tenant-private upload GA (F8) — private content behind the M2 isolation guarantees (ADR-020/026).

Making private upload generally available is *not* new isolation machinery — that would be a
second, weaker path. It is a thin, rights-first admission step that tags a tenant's uploaded
document into that tenant's scope, then hands it to the *same* mandatory-predicate + RLS
enforcement every other passage already rides.

Two rules the admission step must never break:

* **Feature-gated.** Only a plan granting ``private_upload`` may upload; an upload request
  from a plan without it is refused (ADR-022/023).
* **Rights-tagged before exposure.** The document is stamped ``tenant_scope = <uploader's
  tenant>``, ``channel = tenant_private`` *before* any Passage is created, and the three
  controlling fields are denormalised onto every Passage (ADR-012). A private upload can
  never enter the shared scope, so it can never be pooled into the shared corpus.

The sandboxed parse (ADR-026) and the physical per-tenant partition (ADR-020) are the
ingest/infra seams already established in M4; this module owns the *admission and tagging*
contract that makes the isolation gate hold over uploads.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from policy_schema.models import (
    SHARED,
    Anchor,
    Document,
    Passage,
    Visibility,
)

from policy_api.access.entitlements import Entitlement
from policy_api.access.plans import FEATURE_PRIVATE_UPLOAD


class UploadNotPermittedError(PermissionError):
    """Raised when a principal without the ``private_upload`` feature attempts an upload."""


@dataclass(frozen=True, slots=True)
class UploadRequest:
    """What an uploader supplies: an id, a title, and the already-parsed passage texts.

    Note it carries *no* ``tenant_scope`` — the uploader does not get to declare scope. The
    admission step derives it from the authenticated entitlement, so a client cannot mark
    its upload ``shared`` and leak it into the pooled corpus.
    """

    document_id: str
    title: str
    passage_texts: Sequence[str]
    visibility: Visibility = "full_text"


@dataclass(frozen=True, slots=True)
class UploadedDocument:
    """A rights-tagged private document plus its scoped passages, for the private partition."""

    document: Document
    passages: tuple[Passage, ...]


def accept_upload(request: UploadRequest, *, entitlement: Entitlement) -> UploadedDocument:
    """Admit a tenant-private upload: feature-gate, then rights-tag into the uploader's scope.

    The resulting Document and every Passage carry ``tenant_scope = entitlement.billing_tenant_id``
    (never ``shared``) and ``channel = tenant_private``, so the existing mandatory-predicate
    and RLS layers isolate them exactly as they isolate any private row (ADR-012/020).
    """
    if FEATURE_PRIVATE_UPLOAD not in entitlement.features:
        raise UploadNotPermittedError(
            f"plan {entitlement.plan_id!r} does not grant {FEATURE_PRIVATE_UPLOAD!r}"
        )

    tenant = entitlement.billing_tenant_id
    if tenant == SHARED:  # defensive: the acting tenant is never the shared sentinel
        raise UploadNotPermittedError("cannot upload into the shared corpus")

    manifestation_id = f"{request.document_id}-m1"
    document = Document(
        id=request.document_id,
        work_id=f"{request.document_id}-work",
        title=request.title,
        source_url=f"tenant-upload://{tenant}/{request.document_id}",
        visibility=request.visibility,
        tenant_scope=tenant,  # private to the uploader — the load-bearing tag
        channel="tenant_private",
        # A tenant's own upload is theirs to have AI generated over; redistribution stays off
        # by default (they may not redistribute others' derived content).
        may_generate_ai_derivative=True,
        redistribution_allowed=False,
    )

    passages: list[Passage] = []
    for i, text in enumerate(request.passage_texts):
        anchor = Anchor(
            manifestation_id=manifestation_id,
            parse_version=1,
            page=1,
            char_start=0,
            char_end=len(text),
            section_path=f"upload/{i}",
        )
        passages.append(
            Passage(
                id=f"{request.document_id}-p{i}",
                manifestation_id=manifestation_id,
                parse_version=1,
                kind="paragraph",
                text=text,
                anchor=anchor,
                # Controlling fields denormalised from the Document (ADR-012) — this is what
                # lets the vector/lexical stores isolate the upload without a join.
                tenant_scope=tenant,
                visibility=request.visibility,
                may_generate_ai_derivative=True,
            )
        )

    return UploadedDocument(document=document, passages=tuple(passages))


__all__ = [
    "UploadNotPermittedError",
    "UploadRequest",
    "UploadedDocument",
    "accept_upload",
]
