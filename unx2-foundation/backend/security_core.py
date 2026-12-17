"""UNX2 authentication primitives: PBKDF2 passwords and HMAC bearer tokens."""
from __future__ import annotations
import base64, hashlib, hmac, json, secrets, time
ITERATIONS=310000
TOKEN_TTL=28800

def _b64(data): return base64.urlsafe_b64encode(data).rstrip(b"=").decode()
def _unb64(value): return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))

def hash_password(password, salt=None):
    if not isinstance(password,str) or len(password)<14: raise ValueError("password_must_be_at_least_14_characters")
    salt=salt or secrets.token_bytes(16)
    digest=hashlib.pbkdf2_hmac("sha256",password.encode(),salt,ITERATIONS)
    return "pbkdf2_sha256$"+str(ITERATIONS)+"$"+_b64(salt)+"$"+_b64(digest)

def verify_password(password, encoded):
    try:
        algo,iters,salt,digest=encoded.split("$")
        if algo!="pbkdf2_sha256" or int(iters)!=ITERATIONS: return False
        actual=hashlib.pbkdf2_hmac("sha256",password.encode(),_unb64(salt),int(iters))
        return hmac.compare_digest(actual,_unb64(digest))
    except (ValueError,TypeError,AttributeError): return False

def init_auth_schema(db):
    db.execute("CREATE TABLE IF NOT EXISTS auth_users(username TEXT PRIMARY KEY,password_hash TEXT NOT NULL,role TEXT NOT NULL,created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)")

def bootstrap_admin(connect, username, password):
    if not username or not password: return False
    if len(password)<14: raise ValueError("UNX2_BOOTSTRAP_PASSWORD must contain at least 14 characters")
    with connect() as db:
        if db.execute("SELECT 1 FROM auth_users WHERE username=?",(username,)).fetchone(): return False
        db.execute("INSERT INTO auth_users(username,password_hash,role) VALUES(?,?,?)",(username,hash_password(password),"admin"))
        db.execute("INSERT OR IGNORE INTO tenant_memberships(username,tenant_id,role) VALUES(?,?,?)",(username,"tenant-default","admin"))
    return True

def authenticate(connect, username, password):
    if not isinstance(username,str) or not isinstance(password,str): return None
    with connect() as db: row=db.execute("SELECT username,password_hash,role FROM auth_users WHERE username=?",(username,)).fetchone()
    if not row or not verify_password(password,row["password_hash"]): return None
    return {"username":row["username"],"role":row["role"]}

def issue_token(user, secret):
    if not isinstance(secret,str) or len(secret)<32: raise ValueError("UNX2_AUTH_SECRET must be at least 32 characters")
    payload={"sub":user["username"],"role":user["role"],"iat":int(time.time()),"exp":int(time.time())+TOKEN_TTL}
    body=_b64(json.dumps(payload,separators=(",",":"),sort_keys=True).encode())
    signature=_b64(hmac.new(secret.encode(),body.encode(),hashlib.sha256).digest())
    return body+"."+signature

def verify_bearer(header, secret):
    if not isinstance(header,str) or not header.startswith("Bearer ") or len(secret)<32: return None
    try:
        body,signature=header[7:].split(".",1)
        expected=_b64(hmac.new(secret.encode(),body.encode(),hashlib.sha256).digest())
        if not hmac.compare_digest(signature,expected): return None
        payload=json.loads(_unb64(body))
        if int(payload["exp"])<=int(time.time()): return None
        if payload["role"] not in ("admin","operator","reader"): return None
        return {"username":payload["sub"],"role":payload["role"]}
    except (ValueError,KeyError,TypeError,json.JSONDecodeError): return None
