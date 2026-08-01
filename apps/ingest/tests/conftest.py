"""Shared test helpers: a deterministic in-process parser and page-bytes builder.

The CI gate tests must not depend on real PDF bytes or a real parser (that is the
skip-guarded live path, ADR-054), so ``FakeParser`` implements the ``Parser`` protocol over
plain UTF-8 bytes split on form-feeds, reusing the real ``_extract_page`` structure logic.
"""

from __future__ import annotations

from collections.abc import Callable

import pytest
from policy_ingest.parse import ParsedDocument, Parser, _confidence, _extract_page


class FakeParser:
    """A ``Parser`` over UTF-8 bytes (pages split on ``\\f``); confidence is overridable."""

    def __init__(
        self, name: str = "fake", version: str = "1", confidence: float | None = None
    ) -> None:
        self.name = name
        self.version = version
        self._confidence = confidence

    def parse(self, data: bytes, *, manifestation_id: str, parse_version: int) -> ParsedDocument:
        page_texts = data.decode("utf-8").split("\f")
        pages = tuple(
            _extract_page(text, i + 1, manifestation_id) for i, text in enumerate(page_texts)
        )
        conf = self._confidence if self._confidence is not None else _confidence(pages)
        return ParsedDocument(
            manifestation_id=manifestation_id,
            parse_version=parse_version,
            parser_name=self.name,
            parser_version=self.version,
            tier="local",
            confidence=conf,
            pages=pages,
        )


@pytest.fixture
def pages_to_bytes() -> Callable[[list[str]], bytes]:
    def _build(page_texts: list[str]) -> bytes:
        return "\f".join(page_texts).encode("utf-8")

    return _build


@pytest.fixture
def make_parser() -> Callable[..., Parser]:
    def _make(**kwargs: object) -> Parser:
        return FakeParser(**kwargs)  # type: ignore[arg-type]

    return _make
