"""RSA keys and certificates for the emulator, with Python alone: a player's computer has no openssl.exe.

They are only for the game on this computer, which trusts our CA because the loader gives it that. Nothing here is for the
internet: the numbers are not computed in constant time.

The files are those that OpenSSL reads and writes too (PEM; keys as PKCS#8), so those it made before still work."""
import base64
import datetime
import hashlib
import math
import secrets
import textwrap

E = 65537
SMALL = [n for n in range(3, 2000, 2) if all(n % k for k in range(3, math.isqrt(n) + 1, 2))]


# ---- DER (X.690) ----
def der(tag, *parts):
    body = b"".join(parts)
    size = len(body)
    if size < 128:
        return bytes([tag, size]) + body
    long = size.to_bytes((size.bit_length() + 7) // 8, "big")
    return bytes([tag, 128 | len(long)]) + long + body


def number(n):
    return der(2, n.to_bytes(n.bit_length() // 8 + 1, "big"))


def oid(text):
    first, second, *rest = map(int, text.split("."))
    out = bytes([40 * first + second])
    for n in rest:
        part = [n & 127]
        while n := n >> 7:
            part.append(n & 127 | 128)
        out += bytes(reversed(part))
    return der(6, out)


def sequence(*parts):
    return der(0x30, *parts)


def bits(body):
    return der(3, b"\0", body)


def read(body, at=0):
    """(tag, what is in it, where the next one begins)"""
    tag, size, at = body[at], body[at + 1], at + 2
    if size & 128:
        long = size & 127
        size, at = int.from_bytes(body[at:at + long], "big"), at + long
    return tag, body[at:at + size], at + size


def items(body):
    at = 0
    while at < len(body):
        tag, one, at = read(body, at)
        yield tag, one


def pem(kind, body):
    text = "\n".join(textwrap.wrap(base64.b64encode(body).decode(), 64))
    return f"-----BEGIN {kind}-----\n{text}\n-----END {kind}-----\n"


def unpem(text):
    return base64.b64decode("".join(line for line in text.splitlines() if line and not line.startswith("-")))


# ---- RSA ----
RSA = sequence(oid("1.2.840.113549.1.1.1"), der(5))
SHA256_RSA = sequence(oid("1.2.840.113549.1.1.11"), der(5))
SHA256 = sequence(oid("2.16.840.1.101.3.4.2.1"), der(5))


def is_prime(n):
    """Miller-Rabin; 24 rounds are more than enough for a random number of 1024 bits."""
    if any(n % small == 0 for small in SMALL):
        return False
    odd, twos = n - 1, 0
    while odd % 2 == 0:
        odd, twos = odd // 2, twos + 1
    for _ in range(24):
        x = pow(secrets.randbelow(n - 3) + 2, odd, n)
        if x in (1, n - 1):
            continue
        for _ in range(twos - 1):
            x = x * x % n
            if x == n - 1:
                break
        else:
            return False
    return True


def prime(size):
    while True:
        n = secrets.randbits(size) | 3 << size - 2 | 1  # the two highest bits: the product has all its bits
        if n % E != 1 and is_prime(n):
            return n


class Key:
    def __init__(self, n, d, p, q):
        self.n, self.d, self.p, self.q = n, d, p, q
        self.size = (n.bit_length() + 7) // 8

    @classmethod
    def new(cls, size=2048):
        p, q = prime(size // 2), prime(size // 2)
        while abs(p - q).bit_length() < size // 2 - 100:
            q = prime(size // 2)
        return cls(p * q, pow(E, -1, math.lcm(p - 1, q - 1)), p, q)

    @classmethod
    def load(cls, path):
        with open(path, encoding="ascii") as f:
            text = f.read()
        body = read(unpem(text))[1]
        if "BEGIN PRIVATE KEY" in text:  # PKCS#8: a version, the kind of key, and the PKCS#1 one
            body = read([one for _, one in items(body)][2])[1]
        _, n, e, d, p, q = [int.from_bytes(one, "big") for _, one in items(body)][:6]
        if e != E:
            raise ValueError(f"{path}: not one of our keys")
        return cls(n, d, p, q)

    def save(self, path):
        inner = sequence(*map(number, (0, self.n, E, self.d, self.p, self.q, self.d % (self.p - 1), self.d % (self.q - 1),
                                       pow(self.q, -1, self.p))))
        with open(path, "w", encoding="ascii", newline="\n") as f:
            f.write(pem("PRIVATE KEY", sequence(number(0), RSA, der(4, inner))))

    def public(self):
        """SubjectPublicKeyInfo"""
        return sequence(RSA, bits(self.numbers()))

    def numbers(self):
        return sequence(number(self.n), number(E))

    def raw(self, blob):
        """What `blob` was before somebody used the public key on it, as long as the key; None if it is too large"""
        value = int.from_bytes(blob, "big")
        return pow(value, self.d, self.n).to_bytes(self.size, "big") if value < self.n else None

    def sign(self, body):
        """PKCS#1 v1.5 with SHA-256"""
        digest = sequence(SHA256, der(4, hashlib.sha256(body).digest()))
        return self.raw(b"\0\1" + b"\xff" * (self.size - len(digest) - 3) + b"\0" + digest)


def unpad_oaep(raw):
    """RFC 8017, 7.1.2, with SHA-1 and no label. None if it is something else."""
    def mask(seed, size):
        return b"".join(hashlib.sha1(seed + n.to_bytes(4, "big")).digest() for n in range(size // 20 + 1))[:size]

    def xor(a, b):
        return bytes(x ^ y for x, y in zip(a, b))
    seed, data = raw[1:21], raw[21:]
    seed = xor(seed, mask(data, 20))
    data = xor(data, mask(seed, len(data)))
    text = data[20:].lstrip(b"\0")
    return text[1:] if not raw[0] and data[:20] == hashlib.sha1().digest() and text[:1] == b"\1" else None


# ---- certificates (X.509 v3) ----
def name(text):
    return sequence(der(0x31, sequence(oid("2.5.4.3"), der(12, text.encode()))))


def extension(kind, body, critical=False):
    return sequence(oid(kind), der(1, b"\xff") if critical else b"", der(4, body))


def certificate(subject, key, days, issuer, issuer_key, host=None):
    """For a host, or without one for a CA. As PEM."""
    def date(moment):
        return der(0x17, moment.strftime("%y%m%d%H%M%SZ").encode())
    now = datetime.datetime.now(datetime.timezone.utc)
    ids = [hashlib.sha1(k.numbers()).digest() for k in (key, issuer_key)]
    more = [extension("2.5.29.14", der(4, ids[0])), extension("2.5.29.35", sequence(der(0x80, ids[1])))]
    if host:
        more += [extension("2.5.29.19", sequence()), extension("2.5.29.17", sequence(der(0x82, host.encode("idna")))),
                 extension("2.5.29.37", sequence(oid("1.3.6.1.5.5.7.3.1")))]  # for servers
    else:
        more += [extension("2.5.29.19", sequence(der(1, b"\xff")), True), extension("2.5.29.15", der(3, b"\1\6"), True)]  # signs
    body = sequence(der(0xA0, number(2)), number(secrets.randbits(126) | 1), SHA256_RSA, name(issuer),
                    sequence(date(now - datetime.timedelta(days=1)), date(now + datetime.timedelta(days=days))), name(subject),
                    key.public(), der(0xA3, sequence(*more)))
    return pem("CERTIFICATE", sequence(body, SHA256_RSA, bits(issuer_key.sign(body))))
