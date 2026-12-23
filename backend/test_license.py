from backend.security import (
    generate_license_key,
    hash_license_key
)

key1 = generate_license_key()
key2 = generate_license_key()

hash1 = hash_license_key(key1)
hash2 = hash_license_key(key2)

assert key1.startswith("ENT-")
print("PASS: Correct license prefix")

assert key1 != key2
print("PASS: Different license keys")

assert len(hash1) == 64
print("PASS: Correct hash length")

assert hash_license_key(key1) == hash1
print("PASS: Deterministic hashing")

assert hash1 != hash2
print("PASS: Different license hashes")

assert hash_license_key(key1 + "X") != hash1
print("PASS: Modified key rejected by hash comparison")

print("\nAll license security tests passed.")