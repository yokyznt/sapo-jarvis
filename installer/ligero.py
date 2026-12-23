import hashlib
import hmac
import sys
import types


class SHA256:
    name = "sha256"
    digest_size = 32


class HKDF:
    def __init__(self, algorithm, length, salt, info, backend=None):
        self.hash = getattr(hashlib, algorithm.name)
        self.length = length
        self.salt = salt or bytes(algorithm.digest_size)
        self.info = info or b""

    def derive(self, key):
        seed = hmac.new(self.salt, key, self.hash).digest()
        block, out, n = b"", b"", 1
        while len(out) < self.length:
            block = hmac.new(seed, block + self.info + bytes([n]), self.hash).digest()
            out += block
            n += 1
        return out[: self.length]


def install():
    parts = ("cryptography", "cryptography.hazmat", "cryptography.hazmat.primitives", "cryptography.hazmat.primitives.hashes", "cryptography.hazmat.primitives.kdf", "cryptography.hazmat.primitives.kdf.hkdf")
    made = {}
    for name in parts:
        module = types.ModuleType(name)
        module.__path__ = []
        made[name] = module
        above, _, leaf = name.rpartition(".")
        if above:
            setattr(made[above], leaf, module)
    made[parts[3]].SHA256 = SHA256
    made[parts[5]].HKDF = HKDF
    sys.modules.update(made)


if getattr(sys, "frozen", False):
    install()
