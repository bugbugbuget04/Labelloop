"""Password hashing with scrypt, from Python's own standard library (no extra package).

A hash is one-way: we can check a password against it, but nobody (us included) can turn
it back into the password. The random salt means two users with the same password still
get different hashes. scrypt is deliberately slow and memory-hungry, so guessing millions
of passwords from a stolen database is expensive.

Stored format:  scrypt$n$r$p$salt_hex$hash_hex
"""
import hashlib
import hmac
import secrets

N, R, P = 2**14, 8, 1   # OWASP's minimum for scrypt
MIN_LENGTH = 8


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=N, r=R, p=P, dklen=32)
    return f"scrypt${N}${R}${P}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str | None) -> bool:
    """True if `password` matches `stored`. A missing or broken hash never matches,
    but we still do the slow work, so the answer takes the same time either way."""
    try:
        _, n, r, p, salt_hex, digest_hex = (stored or "").split("$")
        n, r, p, salt, expected = int(n), int(r), int(p), bytes.fromhex(salt_hex), bytes.fromhex(digest_hex)
    except ValueError:
        n, r, p, salt, expected = N, R, P, b"\0" * 16, b""
    digest = hashlib.scrypt(password.encode(), salt=salt, n=n, r=r, p=p, dklen=32)
    return bool(expected) and hmac.compare_digest(digest, expected)
