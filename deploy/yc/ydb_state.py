"""Transactional, encrypted checkpoints of the shortlinks SQLite data in a separate YDB table.

The in-process copy is disposable. Each invocation reads the authoritative revision.
Write transactions only update changed blocks, and compare the prior revision
under SerializableReadWrite. Neither a temporary path nor an old deployment can
replace a newer revision. The legacy links/daily_clicks tables are never modified.
"""
import base64
import hashlib
import hmac
import json
import os
import zlib
from pathlib import Path
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

BLOCK = 128 * 1024
TABLE = "aelprod_v014_blocks"
SCOPE = b"aelprod-ru / v014 / "
ROOT = Path(__file__).resolve().parent

class Collision(Exception):
    pass

def cipher(key):
    return AESGCM(hmac.digest(key, SCOPE+b"checkpoint-key", "sha256"))

def seal(key, purpose, raw):
    nonce = os.urandom(12)
    return nonce+cipher(key).encrypt(nonce, zlib.compress(raw), SCOPE+purpose)

def unseal(key, purpose, data):
    return zlib.decompress(cipher(key).decrypt(data[:12],data[12:],SCOPE+purpose))

def pack(key, old, raw):
    if not raw.startswith(b'SQLite format 3\0'):
        raise ValueError('invalid database')
    hashes, changed = [], {}
    for i, start in enumerate(range(0,len(raw),BLOCK)):
        chunk = raw[start:start+BLOCK]
        digest = hashlib.sha256(chunk).hexdigest()
        hashes.append(digest)
        if old[start:start+BLOCK] != chunk:
            changed[i+1] = seal(key, str(i+1).encode(), chunk)
    changed[0] = seal(key, b'manifest', json.dumps(hashes).encode())
    return changed

def unpack(key, head, read, cached=b''):
    hashes = json.loads(unseal(key,b'manifest',head))
    out = bytearray()
    for i,digest in enumerate(hashes):
        part = cached[i*BLOCK:(i+1)*BLOCK]
        if hashlib.sha256(part).hexdigest() != digest:
            part = unseal(key,str(i+1).encode(), read(i+1))
        if not hmac.compare_digest(hashlib.sha256(part).hexdigest(), digest):
            raise ValueError('invalid block')
        out.extend(part)
    if not out.startswith(b'SQLite format 3\0'):
        raise ValueError('invalid snapshot')
    return bytes(out)

GET = f'DECLARE $n AS Uint64; SELECT ver, payload FROM {TABLE} WHERE block_id=$n;'
PUT = (f'DECLARE $n AS Uint64; DECLARE $v AS Uint64; DECLARE $b AS String; '
       f'UPSERT INTO {TABLE} (block_id,ver,payload) VALUES ($n,$v,$b);')
DDL = f'CREATE TABLE {TABLE} (block_id Uint64, ver Uint64, payload String, PRIMARY KEY (block_id));'

class Storage:
    def __init__(self, key):
        import ydb
        self.key = key
        self.ydb = ydb
        self.cache = (0,b'')
        self.driver = ydb.Driver(endpoint=os.environ['YDB_ENDPOINT'],
                                 database=os.environ['YDB_DATABASE'],
                                 credentials=ydb.iam.MetadataUrlCredentials())
        self.driver.wait(fail_fast=True,timeout=5)
        self.pool = ydb.SessionPool(self.driver,size=2)
        self.ready = False

    def ensure(self, s):
        if self.ready:
            return
        # Existing table only. A deployment may never provision a blank store.
        s.describe_table(os.environ['YDB_DATABASE'].rstrip('/')+'/'+TABLE)
        self.ready=True

    def load(self):
        def read(s):
            self.ensure(s)
            get=s.prepare(GET)
            with s.transaction(self.ydb.SerializableReadWrite()) as tx:
                def fetch(n):
                    rows=tx.execute(get,{'$n':n})[0].rows
                    return rows[0] if rows else None
                head=fetch(0)
                if head is None:
                    tx.commit()
                    return 0,b''
                version=head['ver']
                prev,cache=self.cache
                if prev!=version:
                    cache=unpack(self.key,head['payload'],lambda n:fetch(n)['payload'],cache)
                tx.commit()
                return version,cache
        self.cache=self.pool.retry_operation_sync(read,retry_settings=self.ydb.RetrySettings(max_retries=2))
        return self.cache

    def store(self, ver, old, new):
        changed=pack(self.key,old,new)
        with self.pool.checkout(timeout=3) as s:
            get=s.prepare(GET)
            put=s.prepare(PUT)
            try:
                with s.transaction(self.ydb.SerializableReadWrite()) as tx:
                    rows=tx.execute(get,{'$n':0})[0].rows
                    observed=rows[0]['ver'] if rows else 0
                    if observed!=ver:
                        tx.rollback()
                        raise Collision()
                    for n,chunk in changed.items():
                        tx.execute(put,{'$n':n,'$v':ver+1,'$b':chunk})
                    tx.commit()
            except self.ydb.Aborted as error:
                raise Collision() from error
        self.cache=ver+1,new

    def transport(self):
        import key_wrap
        # The reserved row is outside the block address space. Never overwrite it.
        slot=2**40
        with self.pool.checkout(timeout=4) as s:
            self.ensure(s)
            get=s.prepare(GET)
            with s.transaction(self.ydb.SerializableReadWrite()) as tx:
                result=tx.execute(get,{'$n':slot})[0].rows
                if result:
                    der=result[0]['payload']
                else:
                    raise RuntimeError('missing transport key')
                tx.commit()
                return der
