# test_keys.py: checks server/keys.py: keys, certificates and what the client encrypts. Where OpenSSL is installed, it has to agree.
import hashlib, os, shutil, ssl, subprocess, sys, tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'server'))
import drserver, gate, keys  # noqa: E402

HOST, OPENSSL = 'some.host.example', shutil.which('openssl')
gate.LOGF = drserver.log = lambda text: None


def oaep(message, seed, size=256):
    """A message with the padding that the client gives it (RFC 8017, with SHA-1)."""
    def mask(data, by):
        more = b''.join(hashlib.sha1(by + i.to_bytes(4, 'big')).digest() for i in range(len(data) // 20 + 1))
        return bytes(x ^ y for x, y in zip(data, more))
    block = hashlib.sha1(b'').digest() + bytes(size - len(message) - 42) + b'\1' + message
    block = mask(block, seed)
    return b'\0' + mask(seed, block) + block


def talk(ca, context, host=HOST):
    """A TLS client that trusts only `ca`, and the server's `context`, without a network."""
    a, b, c, d = (ssl.MemoryBIO() for _ in range(4))
    ours = ssl.create_default_context(cafile=ca)
    client, server = ours.wrap_bio(a, b, server_hostname=host), context.wrap_bio(c, d, server_side=True)
    for _ in range(6):
        for side in client, server:
            try: side.do_handshake()
            except ssl.SSLWantReadError: pass
            c.write(b.read()); a.write(d.read())
    client.write(b'hello')
    c.write(b.read())
    return server.read()


def openssl(*args, data=None):
    return subprocess.run([OPENSSL, *args], input=data, capture_output=True, check=True).stdout


with tempfile.TemporaryDirectory() as folder:
    pki = drserver.Pki(folder)
    assert talk(pki.ca_crt, pki.context_for(HOST)) == b'hello'
    again = drserver.Pki(folder)  # the files, not new ones
    assert talk(pki.ca_crt, again.context_for(HOST)) == b'hello' and len(os.listdir(folder)) == 4, os.listdir(folder)
    try: talk(pki.ca_crt, pki.context_for(HOST), 'another.example')
    except ssl.SSLCertVerificationError: pass
    else: raise AssertionError('a certificate for another host')

    login = gate.LoginKey(folder)
    assert gate.LoginKey(folder).key.d == login.key.d and login.decrypt(b'\xff' * 256) == (None, None) and login.decrypt(b'') == (None, None)
    value = int.from_bytes(b'\0\2' + b'\7' * 242 + b'\0' + b'session key', 'big')
    text = pow(value, keys.E, login.key.n).to_bytes(256, 'big')
    assert login.decrypt(text)[0] == 'pkcs1', login.decrypt(text)
    for seed in range(2000):  # OAEP is random, and some of it begins like PKCS #1
        text = oaep(b'session key', seed.to_bytes(20, 'big'))
        if text[1] == 2 and b'\0' in text[2:]: break
    else: raise AssertionError('no such text')
    assert login.decrypt(pow(int.from_bytes(text, 'big'), keys.E, login.key.n).to_bytes(256, 'big')) == ('oaep', b'session key')
    if OPENSSL:
        crt = os.path.join(folder, HOST + '.crt')
        assert b'OK' in openssl('verify', '-x509_strict', '-CAfile', pki.ca_crt, crt)
        assert b'RSA key ok' in openssl('rsa', '-in', os.path.join(folder, 'gate_login.key'), '-check', '-noout')
        for mode, name in ('pkcs1', 'pkcs1'), ('oaep', 'oaep'):
            for message in b'session key', b'', b'\1' * 100:
                blob = openssl('pkeyutl', '-encrypt', '-pubin', '-inkey', login.pub, '-pkeyopt', f'rsa_padding_mode:{mode}', data=message)
                assert login.decrypt(blob) == (name, message), (mode, message, login.decrypt(blob))

if OPENSSL:  # the folder of somebody who played before, when OpenSSL made the files
    with tempfile.TemporaryDirectory() as folder:
        ca = [os.path.join(folder, 'ca' + x) for x in ('.key', '.crt')]
        openssl('req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-keyout', ca[0], '-out', ca[1], '-days', '3650', '-subj', '/CN=' + drserver.CA,
                '-addext', 'basicConstraints=critical,CA:TRUE', '-addext', 'keyUsage=critical,keyCertSign,cRLSign')
        login = [os.path.join(folder, 'gate_login' + x) for x in ('.key', '.pub')]
        openssl('genpkey', '-algorithm', 'RSA', '-pkeyopt', 'rsa_keygen_bits:2048', '-out', login[0])
        openssl('pkey', '-in', login[0], '-pubout', '-out', login[1])
        assert talk(ca[1], drserver.Pki(folder).context_for(HOST)) == b'hello'
        key = gate.LoginKey(folder)
        assert keys.pem('PUBLIC KEY', key.key.public()).split() == key.pem.decode().split()
print('keys: ok' + ('' if OPENSSL else ' (without OpenSSL to compare with)'))
