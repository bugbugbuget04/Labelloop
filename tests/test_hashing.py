from app.hashing import content_hash, normalize_text


def test_hash_ignores_spaces_and_newlines_at_the_ends():
    assert content_hash("Hi") == content_hash("  Hi\n")


def test_hash_keeps_case_different():
    assert content_hash("Hi") != content_hash("hi")


def test_normalize_only_trims_the_ends():
    assert normalize_text("  a  b \n") == "a  b"
