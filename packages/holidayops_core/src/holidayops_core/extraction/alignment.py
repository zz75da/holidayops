"""Align a quote returned by the LLM to the source text (ADR 008, LangExtract-style).

Tiers, first hit wins:
1. exact      - the quote is a substring of the (NFC) source;
2. normalized - substring after case folding, whitespace collapsing and typographic
                quote/dash folding (models often "tidy" a quote);
3. fuzzy      - best partial match (rapidfuzz) at or above a calibrated threshold;
4. none       - not found: the field gets confidence 0 and must be reviewed by a human.

Offsets are Unicode code points into the NFC source (Python ``str`` indices), never bytes,
so the back-office can highlight accented text correctly. ``end`` is exclusive.
"""

import unicodedata
from dataclasses import dataclass
from enum import StrEnum

from rapidfuzz import fuzz

# Calibrated on the dev set (evaluation/reports): below this, paraphrases start to pass.
DEFAULT_FUZZY_THRESHOLD = 0.85
# Fuzzy matching on very short strings ("2", "May") is meaningless: exact tiers only.
MIN_FUZZY_LENGTH = 6

_FOLD = str.maketrans(
    {
        "\u2018": "'",
        "\u2019": "'",
        "\u201a": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u201e": '"',
        "\u00ab": '"',
        "\u00bb": '"',
        "\u2013": "-",
        "\u2014": "-",
        "\u2212": "-",
    }
)


class MatchKind(StrEnum):
    EXACT = "exact"
    NORMALIZED = "normalized"
    FUZZY = "fuzzy"
    NONE = "none"


@dataclass(frozen=True)
class Alignment:
    kind: MatchKind
    start: int | None
    end: int | None
    score: float  # 0..1; 1.0 for exact and normalized matches

    @property
    def found(self) -> bool:
        return self.kind is not MatchKind.NONE


NOT_FOUND = Alignment(MatchKind.NONE, None, None, 0.0)


def nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text)


@dataclass(frozen=True)
class _Folded:
    text: str
    origin: tuple[int, ...]  # folded index -> source index


def _fold(text: str) -> _Folded:
    """Fold text while keeping a map back to the original code-point offsets."""
    chars: list[str] = []
    origin: list[int] = []
    for i, raw in enumerate(text.translate(_FOLD)):
        if raw.isspace():
            if chars and chars[-1] == " ":
                continue
            chars.append(" ")
            origin.append(i)
            continue
        low = raw.lower()
        chars.append(low if len(low) == 1 else raw)  # keep 1:1 length (e.g. "İ")
        origin.append(i)
    return _Folded("".join(chars), tuple(origin))


def align(  # noqa: PLR0911 - one early return per tier reads best
    quote: str, source: str, *, threshold: float = DEFAULT_FUZZY_THRESHOLD
) -> Alignment:
    """Locate ``quote`` in ``source`` (which must already be NFC-normalised)."""
    quote = nfc(quote).strip()
    if not quote or not source:
        return NOT_FOUND

    start = source.find(quote)
    if start >= 0:
        return Alignment(MatchKind.EXACT, start, start + len(quote), 1.0)

    folded_source = _fold(source)
    folded_quote = _fold(quote).text.strip()
    if not folded_quote:
        return NOT_FOUND
    hit = folded_source.text.find(folded_quote)
    if hit >= 0:
        return _mapped(MatchKind.NORMALIZED, folded_source, hit, hit + len(folded_quote), 1.0)

    if len(folded_quote) < MIN_FUZZY_LENGTH:
        return NOT_FOUND
    best = fuzz.partial_ratio_alignment(
        folded_quote, folded_source.text, score_cutoff=threshold * 100
    )
    if best is None or best.dest_end <= best.dest_start:
        return NOT_FOUND
    return _mapped(MatchKind.FUZZY, folded_source, best.dest_start, best.dest_end, best.score / 100)


def _mapped(kind: MatchKind, folded: _Folded, start: int, end: int, score: float) -> Alignment:
    return Alignment(kind, folded.origin[start], folded.origin[end - 1] + 1, round(score, 4))
