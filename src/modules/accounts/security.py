import base64
import hashlib
import hmac
import os

ITERATIONS = 600000

def hash_password(password):
    salt = os.urandom(16)
    key = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, ITERATIONS, dklen=32)
    return "pbkdf2_sha256${}${}${}".format(
        ITERATIONS,
        base64.b64encode(salt).decode(),
        base64.b64encode(key).decode(),
    )

def verify_password(password, stored):
    try:
        _, iters, salt_b64, key_b64 = stored.split("$")
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(key_b64)
        key = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, int(iters), dklen=len(expected))
        return hmac.compare_digest(key, expected)
    except Exception:
        return False
