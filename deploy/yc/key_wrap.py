"""RSA OAEP transport. The runtime generates its transport key inside Yandex.
The encrypted data key belongs to the function settings, separate from YDB.
"""
import base64
from cryptography.hazmat.primitives import hashes,serialization
from cryptography.hazmat.primitives.asymmetric import padding,rsa
LABEL=b'aelprod.ru/aelprod-shortlinks/v014/key'
def oaep():
    return padding.OAEP(mgf=padding.MGF1(hashes.SHA256()),algorithm=hashes.SHA256(),label=LABEL)

def create():
    return rsa.generate_private_key(public_exponent=65537,key_size=3072).private_bytes(
        serialization.Encoding.DER,serialization.PrivateFormat.PKCS8,serialization.NoEncryption())

def public(der):
    pub=serialization.load_der_private_key(der,None).public_key()
    return base64.b64encode(pub.public_bytes(serialization.Encoding.DER,serialization.PublicFormat.SubjectPublicKeyInfo)).decode()

def enclose(pub_b64, key):
    pub=serialization.load_der_public_key(base64.b64decode(pub_b64,validate=True))
    if not isinstance(pub,rsa.RSAPublicKey) or pub.key_size!=3072 or len(key)!=32:
        raise ValueError('bad transport key')
    return base64.b64encode(pub.encrypt(key,oaep())).decode()

def recover(der, sealed):
    private=serialization.load_der_private_key(der,None)
    key=private.decrypt(base64.b64decode(sealed,validate=True),oaep())
    if len(key)!=32:
        raise ValueError('bad data key')
    return key
