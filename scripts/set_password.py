"""Give a user an email and password, so they can log in.

    python scripts/set_password.py admin@example.com
    python scripts/set_password.py you@yourmail.com --name "Shezy" --role admin   # new user

The password is typed in hidden (it never appears on screen or in your shell history),
and only its scrypt hash is saved. Setting a password also unlocks a locked account.
"""
import argparse
import getpass
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.db import get_conn  # noqa: E402
from app.passwords import MIN_LENGTH, hash_password  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("email")
    parser.add_argument("--name", help="create the user with this name if the email is new")
    parser.add_argument("--role", choices=["annotator", "reviewer", "admin"], default="annotator")
    args = parser.parse_args()
    email = args.email.strip().lower()

    password = getpass.getpass("New password: ")
    if len(password) < MIN_LENGTH:
        sys.exit(f"too short: use at least {MIN_LENGTH} characters")
    if getpass.getpass("Same password again: ") != password:
        sys.exit("the two passwords don't match")

    with get_conn() as conn:
        row = conn.execute("SELECT id FROM users WHERE email = %s", (email,)).fetchone()
        if row is None:
            if not args.name:
                sys.exit("no user with that email; add --name (and --role) to create one")
            row = conn.execute(
                "INSERT INTO users (name, role, email) VALUES (%s, %s, %s) RETURNING id",
                (args.name, args.role, email),
            ).fetchone()
            print(f"created {args.role} {args.name!r}")
        conn.execute(
            "UPDATE users SET password_hash = %s, failed_logins = 0, locked_until = NULL"
            " WHERE id = %s",
            (hash_password(password), row[0]),
        )
    print(f"password set for {email}")


if __name__ == "__main__":
    main()
