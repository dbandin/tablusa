"""Shared native token grammar and logical anchors."""

import re

FRET = r"(?:[0-9]|[12][0-9]|3[0-6])"
TOKEN = re.compile(
    rf"(?:{FRET}|x)(?:(?:h|p|/|\\){FRET}|~|=|b{FRET}(?:r{FRET})?)"
    r"?\Z"
)
TOKEN_RUN = re.compile(r"[^-|]+")


def valid_token(token: str) -> bool:
    return TOKEN.fullmatch(token) is not None
