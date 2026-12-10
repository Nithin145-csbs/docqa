"""Split page text into overlapping chunks.

Why chunk at all? Embedding models (and the LLM prompt) work best on short,
focused passages. A whole 10-page lease as one vector would be a blurry
average of everything in it.

Why overlap? If a fact straddles a boundary, e.g.

    chunk 1: "...The security deposit is"
    chunk 2: "Rs. 50,000, refundable within 30 days..."

neither chunk answers the question alone. With overlap, the end of chunk 1 is
repeated at the start of chunk 2, so the full sentence lands in one chunk.

Strategy ("recursive" splitting):
  1. Split into paragraphs, then sentences, then words - only as small as needed.
  2. Greedily pack pieces into chunks of at most `chunk_size` characters.
  3. Start each new chunk with the last ~`overlap` characters of the previous
     one, cut on a piece boundary so we never start mid-word.

Chunks never cross pages, so every chunk has exactly one page number to cite.
"""

import re
from dataclasses import dataclass

from app.services.extraction import PageText

_SENTENCE_END = re.compile(r"(?<=[.!?;:])\s+")


@dataclass(frozen=True)
class Chunk:
    text: str
    page: int | None
    chunk_index: int  # position within the document (0, 1, 2, ...)


def _split_to_pieces(text: str, max_len: int) -> list[str]:
    """Break text into pieces no longer than max_len, preferring natural boundaries."""
    pieces: list[str] = []
    for para in [p.strip() for p in text.split("\n\n") if p.strip()]:
        if len(para) <= max_len:
            pieces.append(para)
            continue
        for sent in [s.strip() for s in _SENTENCE_END.split(para) if s.strip()]:
            if len(sent) <= max_len:
                pieces.append(sent)
                continue
            # A single huge "sentence" (e.g. a table row dump): fall back to words.
            current = ""
            for word in sent.split():
                if current and len(current) + 1 + len(word) > max_len:
                    pieces.append(current)
                    current = word
                else:
                    current = f"{current} {word}".strip()
                # A single word longer than max_len is hard-cut.
                while len(current) > max_len:
                    pieces.append(current[:max_len])
                    current = current[max_len:]
            if current:
                pieces.append(current)
    return pieces


def _overlap_tail(pieces: list[str], overlap: int) -> list[str]:
    """Take pieces from the end of a chunk until we have ~`overlap` characters."""
    tail: list[str] = []
    total = 0
    for piece in reversed(pieces):
        if total + len(piece) > overlap:
            break
        tail.insert(0, piece)
        total += len(piece) + 1
    if not tail and pieces and overlap > 0:
        # Last piece alone is longer than the overlap: keep its last `overlap` chars, cut at a space.
        last = pieces[-1][-overlap:]
        space = last.find(" ")
        tail = [last[space + 1 :] if 0 <= space < len(last) - 1 else last]
    return tail


def with_header(filename: str, text: str) -> str:
    """Contextual chunk header: the text we EMBED includes the file name.

    Page 2 of a lease often never says which property it is about:
        "6. Security Deposit. The Tenant has paid ... Rs. 1,60,000"
    With several leases uploaded, "What is the deposit for the Koramangala flat?"
    can't tell this chunk apart from another lease's deposit clause. Embedding
        "[lease_koramangala_bengaluru.pdf] 6. Security Deposit. ..."
    gives the vector that missing context. The passage shown to users is unchanged.
    """
    name = re.sub(r"[_\-.]+", " ", filename.rsplit(".", 1)[0])
    return f"[{name}] {text}"


def chunk_pages(pages: list[PageText], chunk_size: int = 800, overlap: int = 150) -> list[Chunk]:
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive")
    if not 0 <= overlap < chunk_size:
        raise ValueError("overlap must be >= 0 and smaller than chunk_size")

    chunks: list[Chunk] = []
    for page in pages:
        pieces = _split_to_pieces(page.text, chunk_size)
        current: list[str] = []
        current_len = 0
        has_new_content = False  # avoid emitting a chunk that is only overlap
        for piece in pieces:
            added = len(piece) + (1 if current else 0)
            if current and current_len + added > chunk_size:
                chunks.append(Chunk(" ".join(current), page.page, len(chunks)))
                current = _overlap_tail(current, overlap)
                current_len = len(" ".join(current))
                # Make sure overlap + next piece still fits.
                while current and current_len + 1 + len(piece) > chunk_size:
                    current.pop(0)
                    current_len = len(" ".join(current))
                has_new_content = False
                added = len(piece) + (1 if current else 0)
            current.append(piece)
            current_len += added
            has_new_content = True
        if current and has_new_content:
            chunks.append(Chunk(" ".join(current), page.page, len(chunks)))
    return chunks
