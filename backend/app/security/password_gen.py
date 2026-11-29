import secrets
import string

# Excludes visually-confusable characters (0/O, 1/l/I) since this is
# meant to be read off a screen and typed by a student once.
_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZabcdefghjkmnpqrstuvwxyz23456789"


def generate_temp_password(length: int = 10) -> str:
    return "".join(secrets.choice(_ALPHABET) for _ in range(length))
