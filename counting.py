"""
Pure-Python text cleanup and counting (no Anki / Qt imports, so it's testable).
"""

import html
import re

_STYLE_SCRIPT = re.compile(r"<(style|script)\b.*?</\1\s*>", re.I | re.S)
_SOUND = re.compile(r"\[sound:[^\]]*\]", re.I)
_BLOCK_TAGS = re.compile(r"<\s*(br|/?div|/?p|/?li|/?tr|/?h\d)\b[^>]*>", re.I)
_TAGS = re.compile(r"<[^>]*>")
# {{c1::answer}} or {{c1::answer::hint}}  -> answer
# Matches innermost clozes first (body may not contain "{{"), so nesting works.
_CLOZE = re.compile(
    r"\{\{c\d+::((?:(?!\{\{|\}\}|::).)*)(?:::(?:(?!\{\{|\}\}).)*)?\}\}", re.S
)
_WS = re.compile(r"\s+")


def clean_text(raw: str) -> str:
    """Return the visible text of a field: no HTML, media, or cloze markup."""
    txt = _STYLE_SCRIPT.sub(" ", raw)
    txt = _SOUND.sub(" ", txt)
    txt = _BLOCK_TAGS.sub(" ", txt)
    txt = _TAGS.sub("", txt)  # also removes <img ...>
    # Cloze can nest; repeat until stable.
    prev = None
    while prev != txt:
        prev = txt
        txt = _CLOZE.sub(r"\1", txt)
    txt = html.unescape(txt).replace("\xa0", " ")
    return _WS.sub(" ", txt).strip()


def count(text: str, metric: str) -> int:
    """metric: 'words' or 'chars'. `text` should already be cleaned."""
    if metric == "chars":
        return len(text)
    return len(text.split())
