"""Caption text shown in the thread. The stored message keeps the original."""

from __future__ import annotations

import re

from app.services.normalize import URL_RE


def visible_caption(text: str, *, stored: bool, source_url: str | None, filename: str | None) -> str:
    if not text:
        return ""
    cleaned = text
    if source_url:
        cleaned = cleaned.replace(source_url, " ")
    if stored:
        for url in URL_RE.findall(cleaned):
            cleaned = cleaned.replace(url, " ")
        if filename:
            cleaned = re.sub(rf"(?m)^\s*{re.escape(filename)}\s*$", "", cleaned)
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()
