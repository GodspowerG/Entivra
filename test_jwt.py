from backend.security import (
    create_access_token,
    decode_access_token
)
import jwt

from datetime import datetime, timedelta, timezone
from backend.security import JWT_SECRET_KEY, JWT_ALGORITHM


token = create_access_token(3)

print("Token generated successfully")

payload = decode_access_token(token)

print("\nDecoded payload:")
print(payload)

print("\nTesting tampered token:")

header, payload, signature = token.split(".")

tampered_token = header + "." + payload + ".invalid"

try:
    decode_access_token(tampered_token)
    print("FAILED: Tampered token accepted")

except jwt.InvalidTokenError:
    print("PASSED: Tampered token rejected")


print("\nTesting expired token:")

expired_payload = {
    "sub": "3",
    "exp": datetime.now(timezone.utc) - timedelta(minutes=1)
}

expired_token = jwt.encode(
    expired_payload,
    JWT_SECRET_KEY,
    algorithm=JWT_ALGORITHM
)

try:
    decode_access_token(expired_token)
    print("FAILED: Expired token accepted")

except jwt.ExpiredSignatureError:
    print("PASSED: Expired token rejected")


print("\nTesting malformed token:")

malformed_token = "hello123"

try:
    decode_access_token(malformed_token)
    print("FAILED: Malformed token accepted")

except jwt.DecodeError:
    print("PASSED: Malformed token rejected")

