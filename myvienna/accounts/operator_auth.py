"""Local operator authentication for My Vienna; the development server stays on loopback."""
import getpass
import hashlib
import hmac
from http.cookies import SimpleCookie, CookieError
import json
import os
from pathlib import Path
import re
import secrets
import threading
import time

COOKIE = "mv_operator"
IDLE = 30 * 60
MAX_AGE = 8 * 60 * 60
def config_path():
    root=Path(os.environ["LOCALAPPDATA"])/"MyViennaPg18"
    name=os.environ.get("MYVIENNA_AUTH_TEST","")
    return root/("operator-test-"+name+".json" if re.fullmatch(r"[a-f0-9]{16}",name) else "operator-password.json")

def derive(password,salt):
    return hashlib.scrypt(password.encode(),salt=salt,n=2**17,r=8,p=1,maxmem=192*1024*1024,dklen=32)

def set_password(password,path):
    if not 14 <= len(password) <= 128:
        raise ValueError("Use a passphrase between 14 and 128 characters.")
    salt=secrets.token_bytes(32)
    verifier=derive(password,salt)
    tmp=path.with_name(path.name+".new-"+secrets.token_hex(4))
    with tmp.open("x",encoding="utf-8") as file:
        json.dump({"scheme":"scrypt-v1","salt":salt.hex(),"verifier":verifier.hex()},file)
    os.replace(tmp,path)

class Operator:
    def __init__(self):
        self.lock=threading.Lock()
        self.verify_lock=threading.BoundedSemaphore(1)
        self.sessions={}
        self.next_try=0.0
        self.failures=0

    def verifier(self):
        try:
            raw=config_path().read_bytes()
            if len(raw)>1024:
                return None
            v=json.loads(raw)
            salt,result=bytes.fromhex(v["salt"]),bytes.fromhex(v["verifier"])
            return (salt,result,hashlib.sha256(raw).digest()) if v["scheme"]=="scrypt-v1" and len(salt)==len(result)==32 else None
        except (OSError,ValueError,TypeError,KeyError):
            return None

    def login(self, password):
        ver=self.verifier()
        if not ver:
            return None,"Operator password is not configured."
        if len(password)>128:
            return None,"Sign-in failed."
        if not self.verify_lock.acquire(blocking=False):
            return None,"Wait a moment before trying again."
        try:
            now=time.monotonic()
            with self.lock:
                if now<self.next_try:
                    return None,"Wait a moment before trying again."
            ok=hmac.compare_digest(derive(password,ver[0]),ver[1])
            with self.lock:
                if not ok:
                    self.failures+=1
                    self.next_try=now+min(2**min(self.failures,6),60)
                    return None,"Sign-in failed."
                self.failures=0
                self.next_try=0.0
                self._purge(now)
                if len(self.sessions)>=32:
                    self.sessions.pop(next(iter(self.sessions)))
                token=secrets.token_urlsafe(32)
                digest=hashlib.sha256(token.encode()).digest()
                self.sessions[digest]=(now, now, ver[2])
                return token,""
        finally:
            self.verify_lock.release()

    def _purge(self,now):
        for key,(issued,touched,fingerprint) in list(self.sessions.items()):
            if now-issued>=MAX_AGE or now-touched>=IDLE:
                self.sessions.pop(key,None)

    def cookie_hash(self, raw):
        if not raw or len(raw)>8192: return None
        try:
            c=SimpleCookie()
            c.load(raw)
            token=c[COOKIE].value
            return hashlib.sha256(token.encode()).digest() if re.fullmatch(r"[A-Za-z0-9_-]{43}",token) else None
        except (CookieError,KeyError):
            return None

    def allowed(self,raw):
        key=self.cookie_hash(raw)
        if not key:
            return False
        ver=self.verifier()
        if not ver:
            return False
        now=time.monotonic()
        with self.lock:
            self._purge(now)
            row=self.sessions.get(key)
            if not row or not hmac.compare_digest(row[2],ver[2]):
                self.sessions.pop(key,None)
                return False
            self.sessions[key]=(row[0],now,row[2])
            return True

    def logout(self,raw):
        key=self.cookie_hash(raw)
        with self.lock:
            self.sessions.pop(key,None)

def cookie(token):
    # This HTTP cookie is strictly for loopback development, never public use.
    return f"{COOKIE}={token}; Path=/; HttpOnly; SameSite=Strict; Max-Age={MAX_AGE if token else 0}"

def private(path):
    return (path=="/pilot" or path.startswith("/pilot/") or path=="/referrals"
            or path.startswith("/referrals/") or path=="/discover/history"
            or path=="/admin" or path.startswith("/admin/") or path=="/staff/bookings")

def login_page(token,problem="",configured=True):
    from myvienna.web_helpers import panel,h,token_input
    note=f'<p class="error" role="alert">{h(problem)}</p>' if problem else ""
    if not configured:
        note+='<p>On this PC, open <strong>Set Owner Password.cmd</strong> in the MyVienna folder. Then return here. Do not send the password in chat.</p>'
    else:
        note+=f'''<form method="post" action="/operator/login">{token_input(token)}
        <label>Owner passphrase<input type="password" name="password" autocomplete="current-password" maxlength="128" required></label>
        <p><button>Sign in</button></p></form>'''
    return panel("PLATFORM OWNER","Operator sign-in (owner only)",note+'<p><a href="/">Go to the visitor guide</a></p>')

def main():
    path=config_path()
    if not path.parent.is_dir():
        raise SystemExit("Set up the local My Vienna database first.")
    first=getpass.getpass("Choose the platform owner passphrase (14 to 128 characters): ")
    second=getpass.getpass("Repeat it: ")
    if first!=second:
        raise SystemExit("Passwords did not match; nothing saved.")
    try:
        set_password(first,path)
    except ValueError as exc:
        raise SystemExit(str(exc)) from None
    print("Owner passphrase saved. Open Owner console and sign in. Existing owner sessions are invalidated.")
