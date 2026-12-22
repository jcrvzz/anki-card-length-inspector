"""
Collection-level scan logic. Takes a Collection; no Qt, so it can be run headless.
"""

from anki.utils import ids2str

from .counting import clean_text, count

ALL_FIELDS = "All fields (combined)"


def group_by_note_type(col, nids) -> dict:
    """{note type id: [note ids]} for the given notes."""
    groups: dict = {}
    if not nids:
        return groups
    for nid, mid in col.db.all(f"select id, mid from notes where id in {ids2str(nids)}"):
        groups.setdefault(mid, []).append(nid)
    return groups


def scan_notes(col, note_ids, field: str, metric: str, threshold: int) -> list:
    """Return [(count, nid, deck, note type, field label, text)] for notes >= threshold."""
    results = []
    for nid in note_ids:
        note = col.get_note(nid)
        if field == ALL_FIELDS:
            text = " ".join(clean_text(v) for v in note.values())
            field_label = "(all)"
        elif field in note:
            text = clean_text(note[field])
            field_label = field
        else:
            continue
        n = count(text, metric)
        if n >= threshold:
            cids = note.card_ids()
            did = col.get_card(cids[0]).did if cids else 0
            deck = col.decks.name_if_exists(did) or ""
            results.append((n, nid, deck, note.note_type()["name"], field_label, text))
    return results
