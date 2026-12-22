"""Text normalization and quote-aware command splitting."""

from __future__ import annotations

import unicodedata

from .shell import NestedTooDeep

MAX_DEPTH = 4  # levels of substitution, the same limit as the parser


def normalize(text: str) -> str:
    """Fold lookalike characters (NFKC), then drop zero-width and other format characters."""
    if text.isascii():  # plain ASCII has nothing to fold or drop
        return text
    folded = unicodedata.normalize("NFKC", text)
    return "".join(ch for ch in folded if unicodedata.category(ch) != "Cf")


def _closing_paren(text: str, start: int) -> int:
    """Index of the ')' that closes a '$(' whose body starts at start, or len(text)."""
    depth = 1
    quote = ""
    i = start
    n = len(text)
    while i < n:
        ch = text[i]
        if ch == "\\" and quote != "'":
            i += 2
            continue
        if quote:
            if ch == quote:
                quote = ""
        elif ch in ("'", '"'):
            quote = ch
        elif ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return n


def split_command(text: str) -> list[str]:
    """Split a command line into the commands it runs.

    Splits on ; && || | & and newlines, and lifts the bodies of $(...) and
    backtick groups out as their own segments. A separator inside single or
    double quotes is plain text and does not split. Segments are stripped and
    empty ones are dropped. Raises NestedTooDeep past the parser's limit: a
    substitution one past it is read only if it holds no other one.
    """
    out: list[str] = []
    _split_into(text, out, 0)
    return [seg for seg in out if seg]


def _split_into(text: str, out: list[str], depth: int) -> None:
    if depth > MAX_DEPTH + 1:  # checked before this level is scanned
        raise NestedTooDeep(f"commands nested more than {MAX_DEPTH} deep")
    buf: list[str] = []

    def flush() -> None:
        out.append("".join(buf).strip())
        buf.clear()

    quote = ""
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if ch == "\\" and quote != "'":
            buf.append(text[i : i + 2])
            i += 2
            continue
        if quote == "'":
            if ch == "'":
                quote = ""
            buf.append(ch)
            i += 1
            continue
        # Outside quotes or inside double quotes: substitutions still run.
        if ch == "$" and text[i + 1 : i + 2] == "(":
            end = _closing_paren(text, i + 2)
            _split_into(text[i + 2 : end], out, depth + 1)
            buf.append(" ")
            i = end + 1
            continue
        if ch == "`":
            end = text.find("`", i + 1)
            end = n if end == -1 else end
            _split_into(text[i + 1 : end], out, depth + 1)
            buf.append(" ")
            i = end + 1
            continue
        if quote == '"':
            if ch == '"':
                quote = ""
            buf.append(ch)
            i += 1
            continue
        if ch in ("'", '"'):
            quote = ch
            buf.append(ch)
            i += 1
            continue
        if ch in (";", "\n", "\r"):
            flush()
            i += 1
            continue
        if ch in ("|", "&"):
            nxt = text[i + 1 : i + 2]
            prev = text[i - 1 : i] if i else ""
            # Redirections such as 2>&1, >&2 and &> are not separators.
            if ch == "&" and (prev in (">", "<") or nxt == ">"):
                buf.append(ch)
                i += 1
                continue
            flush()
            i += 2 if nxt == ch else 1
            continue
        buf.append(ch)
        i += 1
    flush()
