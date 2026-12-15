"""AELITA Links. Optional encrypted vaults, independent of CREW and link stats."""
import base64
import hashlib
import json
import re
import sqlite3
import time
import secrets
from pathlib import Path
from starlette.concurrency import run_in_threadpool
from starlette.responses import HTMLResponse, JSONResponse

MAX_BLOB = 384 * 1024
MAX_VAULTS = 10000
MAX_TOTAL = 512 * 1024 * 1024
MAX_CREATED_MINUTE = 30
INACTIVE = 365 * 86400
PROOF = re.compile(r"[0-9a-f]{64}")
BLOB = re.compile(r"[A-Za-z0-9+/]+={0,2}")

def book(request):
    return HTMLResponse((Path(__file__).parent / "templates" / "book.html").read_text(encoding="utf-8"))

def initialize_book(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS personal_books (
        account BLOB PRIMARY KEY NOT NULL, payload TEXT NOT NULL, size INTEGER NOT NULL,
        revision INTEGER NOT NULL, created INTEGER NOT NULL, touched INTEGER NOT NULL
    ) WITHOUT ROWID""")
    conn.execute("CREATE INDEX IF NOT EXISTS personal_expiry ON personal_books(touched)")
    conn.execute("CREATE INDEX IF NOT EXISTS personal_new ON personal_books(created)")

    conn.executescript("""
        CREATE TABLE IF NOT EXISTS book_codes (
          issuer TEXT NOT NULL, uid INTEGER NOT NULL, digest BLOB UNIQUE NOT NULL, expires INTEGER NOT NULL,
          PRIMARY KEY(issuer,uid), FOREIGN KEY(issuer,uid) REFERENCES analytics_acl(issuer,uid) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS book_staff (
          account BLOB PRIMARY KEY NOT NULL REFERENCES personal_books(account) ON DELETE CASCADE,
          issuer TEXT NOT NULL, uid INTEGER NOT NULL, draft TEXT, UNIQUE(issuer,uid),
          FOREIGN KEY(issuer,uid) REFERENCES analytics_acl(issuer,uid) ON DELETE CASCADE
        );
    """)

def prune_books(conn, now):
    conn.execute("DELETE FROM book_codes WHERE expires<=?",(now,))
    conn.execute("DELETE FROM personal_books WHERE touched <= ?", (int(now) - INACTIVE,))

def response(status=200, **body):
    return JSONResponse(body, status_code=status, headers={"Cache-Control": "no-store"})

def digest(code):
    return hashlib.sha256(("aelprod:crew-pair:"+code).encode("ascii")).digest()

def staff_action(conn,config,account,action,fields,authority):
    if action=="unlink":
        conn.execute("DELETE FROM book_staff WHERE account=?", (account,))
        return response(linked=False)
    who = conn.execute("""SELECT b.uid FROM book_staff b JOIN analytics_acl a
        ON a.uid=b.uid AND a.issuer=b.issuer WHERE b.account=? AND b.issuer=?
        AND a.role IN ('owner','viewer')""", (account,authority)).fetchone()
    if action=="staff":
        return response(linked=bool(who))
    if action=="pair":
        pin=fields["pin"]
        if not isinstance(pin,str) or not re.fullmatch(r"[A-Z2-9]{12}",pin):
            return response(400,error="pin")
        actor=conn.execute("""SELECT c.uid FROM book_codes c JOIN analytics_acl a
            ON a.uid=c.uid AND a.issuer=c.issuer WHERE c.digest=? AND c.issuer=? AND
            c.expires>? AND a.role IN ('owner','viewer')""",(digest(pin),authority,int(time.time()))).fetchone()
        if not actor:
            return response(403,error="pin")
        if conn.execute("SELECT 1 FROM book_staff WHERE account=? OR (issuer=? AND uid=?)",(account,authority,actor["uid"])).fetchone():
            return response(409,error="linked")
        conn.execute("DELETE FROM book_codes WHERE digest=?", (digest(pin),))
        conn.execute("INSERT INTO book_staff(account,issuer,uid) VALUES(?,?,?)",(account,authority,actor["uid"]))
        return response(linked=True)
    if not who:
        return response(403,error="staff")
    code=fields["code"]
    if not isinstance(code,str) or not re.fullmatch("[a-z0-9][a-z0-9-]{0,47}",code):
        return response(400,error="link")
    if not conn.execute("SELECT 1 FROM links WHERE (code=? OR short_code=?) AND active=1",(code,code)).fetchone():
        return response(404,error="link")
    conn.execute("UPDATE book_staff SET draft=? WHERE account=?",(code,account))
    return response(staged=True)

def employee(database, config, actor, action):
    with database(config) as conn:
        conn.execute("BEGIN IMMEDIATE")
        args=(actor["issuer"],actor["uid"])
        if not conn.execute("""SELECT 1 FROM analytics_sessions s JOIN analytics_acl a
                ON a.issuer=s.issuer AND a.uid=s.uid WHERE s.issuer=? AND s.uid=? AND s.expires>?
                AND s.token_hash=? AND a.role IN ('owner','viewer')""", (*args, int(time.time()),actor["token_hash"])).fetchone():
            return {"denied":True}
        if action=="unlink":
            conn.execute("DELETE FROM book_staff WHERE issuer=? AND uid=?",args)
            conn.execute("DELETE FROM book_codes WHERE issuer=? AND uid=?",args)
        if action=="clear":
            conn.execute("UPDATE book_staff SET draft=NULL WHERE issuer=? AND uid=?",args)
        record=conn.execute("SELECT draft FROM book_staff WHERE issuer=? AND uid=?",args).fetchone()
        if record:
            return {"linked":True,"draft":record["draft"]}
        if action=="pin":
            pin="".join(secrets.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789") for _ in range(12))
            conn.execute("INSERT OR REPLACE INTO book_codes VALUES(?,?,?,?)",(*args,digest(pin),int(time.time())+600))
            return {"pin":pin}
        return {}

def transact(database, config, account, action, payload, version, fields, authority):
    now = int(time.time())
    with database(config) as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT * FROM personal_books WHERE account=?", (account,)).fetchone()
        if row and row["touched"] <= now - INACTIVE:
            conn.execute("DELETE FROM personal_books WHERE account=?", (account,))
            row = None
        if action == "create":
            if row:
                return response(409, error="exists")
            count = conn.execute("SELECT count(*) FROM personal_books WHERE created>?", (now-60,)).fetchone()[0]
            if count >= MAX_CREATED_MINUTE or conn.execute("SELECT count(*) FROM personal_books").fetchone()[0] >= MAX_VAULTS:
                return response(429, error="limit")
        elif row is None:
            return response(404, error="unknown")
        elif action in ("pair","staff","unlink","stage"):
            return staff_action(conn,config,account,action,fields,authority)
        elif action == "read":
            if now - row["touched"] >= 3600:
                conn.execute("UPDATE personal_books SET touched=? WHERE account=?", (now,account))
            return response(revision=row["revision"], data=row["payload"])
        elif row["revision"] != version:
            return response(409, error="changed")
        elif action == "delete":
            conn.execute("DELETE FROM personal_books WHERE account=?", (account,))
            return response(deleted=True)
        if conn.execute("SELECT COALESCE(sum(size),0) FROM personal_books WHERE account<>?", (account,)).fetchone()[0] + len(payload) > MAX_TOTAL:
            return response(507, error="capacity")
        if action == "create":
            conn.execute("INSERT INTO personal_books VALUES(?,?,?,1,?,?)", (account,payload,len(payload),now,now))
            return response(201, revision=1)
        conn.execute("UPDATE personal_books SET payload=?,size=?,revision=revision+1,touched=? WHERE account=?", (payload,len(payload),now,account))
        return response(revision=version+1)

async def handle(request, database, origin, authority):
    if request.method in ("GET","HEAD"):
        return response(book=1, maxBytes=MAX_BLOB, crew=bool(authority))
    if request.headers.get("origin") != origin:
        return response(403, error="origin")
    if request.headers.get("content-type","").split(";")[0].strip().lower() != "application/json":
        return response(415, error="type")
    raw=bytearray()
    async for b in request.stream():
        if len(raw)+len(b)>MAX_BLOB+512:
            return response(413,error="size")
        raw.extend(b)
    try:
        data=json.loads(raw)
    except (ValueError, RecursionError):
        return response(400,error="json")
    if not isinstance(data,dict):
        return response(400,error="form")
    proof=data.get("proof")
    if not isinstance(proof,str) or not PROOF.fullmatch(proof):
        return response(401,error="key")
    account=hashlib.sha256(b"aelprod:private:1\0"+bytes.fromhex(proof)).digest()
    action=data.get("action")
    if action not in ("read","create","write","delete","pair","staff","stage","unlink"):
        return response(400,error="action")
    expected={"action","proof"}
    if action in ("write","delete"):
        expected.add("revision")
    if action in ("create","write"):
        expected.add("data")
    if action=="pair":
        expected.add("pin")
    if action=="stage":
        expected.add("code")
    if set(data)!=expected:
        return response(400,error="fields")
    revision=data.get("revision")
    if "revision" in data and (type(revision) is not int or revision < 1 or revision >= 2**53):
        return response(400,error="revision")
    payload=data.get("data","")
    if "data" in data:
        if not isinstance(payload,str) or not 48<=len(payload)<=MAX_BLOB or not BLOB.fullmatch(payload):
            return response(400,error="data")
        try:
            base64.b64decode(payload,validate=True)
        except ValueError:
            return response(400,error="data")
    try:
        return await run_in_threadpool(transact,database,request.app.state.config,account,action,payload,revision,data,authority)
    except sqlite3.Error:
        return response(503,error="busy")

