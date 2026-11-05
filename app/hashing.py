import hashlib


def content_hash(text: str) -> str:
    """The fingerprint stored in items.content_hash (sha256 of the text, as given).

    One shared function so uploads and seeding can never disagree on what
    "the same text" means. No trimming or lower-casing: "Hi" and "hi" are
    different items for now.
    """
    return hashlib.sha256(text.encode("utf-8")).hexdigest()
