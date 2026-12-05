import ast
import math
import re

_BYTE_LITERAL_RE = re.compile(r"^b([\"']).*\1$", re.DOTALL)
_HEX_RUN_RE = re.compile(r"(?:\\x[0-9a-fA-F]{2})+")


def _is_missing(value) -> bool:
    return value is None or (isinstance(value, float) and math.isnan(value))


def _decode_utf8_hex_escapes(text: str) -> str:
    if "\\x" not in text:
        return text

    def _replace(match: re.Match) -> str:
        raw_hex = match.group(0).replace("\\x", "")
        try:
            return bytes.fromhex(raw_hex).decode("utf-8")
        except (ValueError, UnicodeDecodeError):
            return match.group(0)

    return _HEX_RUN_RE.sub(_replace, text)


def decode_byte_literal(value) -> str:
    if _is_missing(value):
        return ""
    text = str(value)
    stripped = text.strip()
    if _BYTE_LITERAL_RE.match(stripped):
        try:
            parsed = ast.literal_eval(stripped)
            if isinstance(parsed, bytes):
                return parsed.decode("utf-8")
        except (SyntaxError, ValueError, UnicodeDecodeError):
            return text
    # Some CSV rows already had their b'...' wrapper stripped, leaving raw escapes.
    decoded = _decode_utf8_hex_escapes(text)
    if "\\'" in decoded:
        decoded = decoded.replace("\\'", "'")
    return decoded


def format_address(address, city, state) -> str:
    parts = [
        cleaned
        for raw in (address, city, state)
        if (cleaned := decode_byte_literal(raw).strip())
    ]
    return ", ".join(parts)


def clean_review_text(value) -> str:
    if _is_missing(value):
        return ""
    text = _decode_utf8_hex_escapes(str(value))
    text = text.replace("\\n", " ").replace("\\r", " ").replace("\\t", " ")
    return " ".join(text.split())
