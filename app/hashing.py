import hashlib


def normalize_text(text: str) -> str:
    """THE one place that decides what counts as "the same text".

    Today that means: ignore spaces/newlines at the start and end. Case is kept
    ("Hi" and "hi" are different items) and spaces inside are kept.
    Everything that stores or hashes an item text (upload, seed, tests) goes
    through here, so they cannot disagree.
    """
    return text.strip()


def content_hash(text: str) -> str:
    """The fingerprint stored in items.content_hash: sha256 of the NORMALIZED text.

    Callers must also store `normalize_text(text)` as the item's text, so the
    stored text and its hash always describe the same string.
    """
    return hashlib.sha256(normalize_text(text).encode("utf-8")).hexdigest()
