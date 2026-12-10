"""Private local accounts and business-onboarding records."""
import hashlib
import hmac
from http.cookies import SimpleCookie, CookieError
import re
import secrets
import threading
import time
from urllib.parse import urlsplit
from uuid import uuid4

from myvienna.infra.sql import P
from myvienna.accounts.operator_auth import derive, IDLE, MAX_AGE
from myvienna.web_helpers import clean, h, options, panel, token_input

COOKIE="mv_account"
EMAIL=re.compile(r"[a-z0-9.!#$%&'*+/=?^_\x60{|}~-]+@[a-z0-9]+(?:[.-][a-z0-9]+)*\.[a-z]{2,63}",re.ASCII)
KINDS={"restaurant":"Restaurant or café","venue":"Event venue","photographer":"Photographer",
       "music":"Music or entertainment","attraction":"Attraction or activity"}
TAGS={"classic":"Classic Vienna","music":"Live Music","outdoor":"Outdoor Dining","dining":"Group Dining",
      "views":"Scenic Views","events":"Private Events","photography":"Photography"}
SCHEMA="""
CREATE TABLE IF NOT EXISTS member_accounts(
 id uuid PRIMARY KEY,email text NOT NULL UNIQUE,
 salt text NOT NULL CHECK(length(salt)=64), verifier text NOT NULL CHECK(length(verifier)=64),
 email_verified_at timestamptz, created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS business_submissions(
 id uuid PRIMARY KEY, owner uuid NOT NULL REFERENCES member_accounts(id),
 market text NOT NULL REFERENCES pilot_markets(id), name text NOT NULL CHECK(length(name) BETWEEN 1 AND 100),
 kind text NOT NULL CHECK(kind IN ('restaurant','venue','photographer','music','attraction')),
 website text NOT NULL, about text NOT NULL CHECK(length(about) BETWEEN 1 AND 1500),
 tags jsonb NOT NULL CHECK(jsonb_typeof(tags)='array'),
 state text NOT NULL DEFAULT 'draft' CHECK(state IN ('draft','pending')),
 created_at timestamptz NOT NULL DEFAULT now(), submitted_at timestamptz,
 CHECK((state='draft' AND submitted_at IS NULL) OR (state='pending' AND submitted_at IS NOT NULL))
);
CREATE INDEX IF NOT EXISTS business_submissions_owner ON business_submissions(owner,created_at DESC);
CREATE INDEX IF NOT EXISTS business_submissions_review ON business_submissions(state,submitted_at DESC);
"""

def cookie(token):
    return f"{COOKIE}={token}; Path=/; HttpOnly; SameSite=Strict; Max-Age={MAX_AGE if token else 0}"

def canonical_email(text):
    email=text.strip().lower()
    if not 3<=len(email)<=254 or not EMAIL.fullmatch(email) or ".." in email or len(email.split("@")[0])>64:
        raise ValueError("Enter a valid email address.")
    return email

class Members:
    def __init__(self,market):
        self.market=market
        self.db=market.store
        self.db.query(SCHEMA)
        self.lock=threading.Lock()
        self.verify_lock=threading.BoundedSemaphore(1)
        self.sessions={}
        self.next_try=0.0
        self.next_registration=0.0
        self.failures=0
        self.dummy_salt=secrets.token_bytes(32)

    def register(self,email,password):
        email=canonical_email(email)
        if not 14<=len(password)<=128:
            raise ValueError("Choose a passphrase between 14 and 128 characters.")
        if not self.verify_lock.acquire(blocking=False):
            raise ValueError("Try again in a moment.")
        try:
            now=time.monotonic()
            with self.lock:
                if now<self.next_registration:
                    raise ValueError("Try again in a moment.")
                self.next_registration=now+3
            salt=secrets.token_bytes(32)
            ver=derive(password,salt)
            id=self.db.query(P+""" INSERT INTO member_accounts(id,email,salt,verifier)
                 SELECT (j->>'id')::uuid,j->>'email',j->>'salt',j->>'verifier' FROM p
                 ON CONFLICT(email) DO NOTHING RETURNING id;""",
                 dict(id=str(uuid4()),email=email,salt=salt.hex(),verifier=ver.hex()))
            if not id:
                raise ValueError("Account could not be created. If you already registered, try signing in.")
            return self.new_session(id,email)
        finally:
            self.verify_lock.release()

    def login(self,email,password):
        try:
            email=canonical_email(email)
        except ValueError:
            email=""
        if len(password)>128 or not self.verify_lock.acquire(blocking=False):
            raise ValueError("Sign-in unavailable. Try again in a moment.")
        try:
            with self.lock:
                if time.monotonic()<self.next_try:
                    raise ValueError("Try again in a moment.")
            rows=self.market.rows("""SELECT a.* FROM member_accounts a CROSS JOIN p
                WHERE a.email=p.j->>'email'""",{"email":email}) if email else []
            row=rows[0] if rows else None
            candidate=derive(password, bytes.fromhex(row["salt"]) if row else self.dummy_salt)
            match=hmac.compare_digest(candidate,bytes.fromhex(row["verifier"]) if row else bytes(32))
            with self.lock:
                if not match or not row:
                    self.failures+=1
                    self.next_try=time.monotonic()+min(2**min(self.failures,6),60)
                    raise ValueError("Email or password is incorrect.")
                self.failures=0
                self.next_try=0.0
            return self.new_session(row["id"],row["email"])
        finally:
            self.verify_lock.release()

    def new_session(self,id,email):
        token=secrets.token_urlsafe(32)
        key=hashlib.sha256(token.encode()).digest()
        now=time.monotonic()
        with self.lock:
            self.purge(now)
            if len(self.sessions)>=64:
                self.sessions.pop(next(iter(self.sessions)))
            self.sessions[key]=(now,now,id,email)
        return token

    def purge(self,now):
        for key,(issued,touched,*_) in list(self.sessions.items()):
            if now-issued>=MAX_AGE or now-touched>=IDLE:
                self.sessions.pop(key,None)

    def key(self,raw):
        if not raw or len(raw)>8192: return None
        try:
            c=SimpleCookie();c.load(raw);value=c[COOKIE].value
            return hashlib.sha256(value.encode()).digest() if re.fullmatch(r"[A-Za-z0-9_-]{43}",value) else None
        except (CookieError,KeyError):
            return None

    def session(self,raw):
        key=self.key(raw)
        now=time.monotonic()
        with self.lock:
            self.purge(now)
            row=self.sessions.get(key)
            if row:
                self.sessions[key]=(row[0],now,*row[2:])
                return {"id":row[2],"email":row[3]}
        return None

    def logout(self,raw):
        with self.lock:
            self.sessions.pop(self.key(raw),None)

    def invalidate_account_sessions(self, identity):
        with self.lock:
            for key, row in list(self.sessions.items()):
                if row[2] == identity:
                    del self.sessions[key]

    def listings(self,owner):
        return self.market.rows("""SELECT b.*,m.city,m.country FROM business_submissions b
            JOIN pilot_markets m ON m.id=b.market CROSS JOIN p
            WHERE b.owner=(p.j->>'owner')::uuid ORDER BY b.created_at DESC LIMIT 100""",dict(owner=owner))

    def create_business(self,owner,d):
        market=next((m["id"] for m in self.market.markets() if m["id"]==d.get("market")),None)
        kind=d.get("kind")
        if not market or kind not in KINDS:
            raise ValueError("Choose a city and business type.")
        website=clean(d,"website",300)
        try:
            u=urlsplit(website)
            if u.scheme!="https" or not u.hostname or "." not in u.hostname or u.username or u.password or u.port:
                raise ValueError
        except ValueError:
            raise ValueError("Enter the HTTPS address of the official business website.") from None
        tags=[key for key in TAGS if d.get("tag_"+key)=="1"]
        if not tags: raise ValueError("Choose at least one category.")
        return self.db.query(P+"""INSERT INTO business_submissions
            (id,owner,market,name,kind,website,about,tags)
            SELECT (j->>'id')::uuid,(j->>'owner')::uuid,j->>'market',j->>'name',j->>'kind',
                   j->>'website',j->>'about',(j->'tags')::jsonb FROM p RETURNING id;""",
            dict(id=str(uuid4()),owner=owner,market=market,kind=kind,website=website,
                 name=clean(d,"name",100),about=clean({"about":" ".join(d.get("about","").split())},"about",1500),tags=tags))

    def submit(self,owner,business):
        if not re.fullmatch(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}",business):
            return False
        return bool(self.db.query(P+""" UPDATE business_submissions AS b SET state='pending',submitted_at=now()
            FROM p WHERE b.id=(p.j->>'id')::uuid AND b.owner=(p.j->>'owner')::uuid AND b.state='draft'
            RETURNING b.id;""",dict(id=business,owner=owner)))

    def review(self):
        return self.market.rows("""SELECT b.id,b.name,b.kind,b.about,b.website,b.tags,b.submitted_at,m.city,m.country,
            d.address,d.phone,d.hours,
            (SELECT COALESCE(json_agg(ph.slot ORDER BY ph.slot),'[]'::json) FROM business_profile_photos ph
             WHERE ph.business=b.id) AS slots
            FROM business_submissions b JOIN pilot_markets m ON m.id=b.market
            LEFT JOIN business_profile_details d ON d.business=b.id
            WHERE b.state='pending' ORDER BY b.submitted_at DESC LIMIT 100""")

def form(token,signup=False,error=""):
    action="/account/register" if signup else "/account/login"
    title="Create an account" if signup else "Sign in"
    autofill="new-password" if signup else "current-password"
    confirm='<label>Repeat passphrase<input type="password" maxlength="128" name="confirm" autocomplete="new-password" required></label>' if signup else ""
    hint="Use at least 14 characters. This local build does not verify email addresses or send messages."
    return panel("MY VIENNA / ACCOUNT",title,f"""<p>Use a test email and a unique passphrase for this local preview.</p>
    {f'<p class="error" role="alert">{h(error)}</p>' if error else ''}
    <form method="post" action="{action}">{token_input(token)}<div class="fields">
    <label>Email<input type="email" name="email" maxlength="254" autocomplete="email" required></label>
    <label>Passphrase<input type="password" name="password" maxlength="128" autocomplete="{autofill}" required></label>
    {confirm}</div><p>{hint if signup else ''}</p>
    <button>{title}</button></form>
    <p>{'<a href="/account/login">Already registered? Sign in</a>' if signup else '<a href="/account/register">Create an account</a>'}</p>
    <p class="fine">Google sign-in is not enabled in this local build. A Maps API key cannot enable sign-in.</p>""")

def tags_view(tags):
    return '<div class="place-tags">'+"".join(f'<span class="place-tag">{h(TAGS[t])}</span>' for t in tags if t in TAGS)+'</div>'

def dashboard(db, member, token):
    markets=options(db.market.markets(),"id",lambda r:f'{r["city"]}, {r["country"]}')
    kinds="".join(f'<option value="{k}">{h(v)}</option>' for k,v in KINDS.items())
    tags="".join(f'<label class="check"><input type="checkbox" name="tag_{k}" value="1"> {h(v)}</label>' for k,v in TAGS.items())
    cards=""
    for r in db.listings(member["id"]):
        cards+=f"""<article class="card"><p class="pill">{'Awaiting local review' if r['state']=='pending' else 'Private draft'}</p>
        <h3>{h(r['name'])}</h3><p>{h(KINDS[r['kind']])} · {h(r['city'])}, {h(r['country'])}</p>
        {tags_view(r['tags'])}<p>{h(r['about'])}</p><p><a href="{h(r['website'])}">Official website</a></p>"""
        cards+=f'<p><a href="/account/business-profile?id={h(r["id"])}">{"Edit details and photos" if r["state"]=="draft" else "View submitted profile"}</a></p>'
        if r["state"]=="draft":
            cards+=f"""<form method="post" action="/account/submit-business">{token_input(token)}
             <input type="hidden" name="id" value="{h(r['id'])}"><button>Submit for local review</button></form>"""
        cards+="</article>"
    return panel("MY VIENNA / ACCOUNT","Your business listings",f"""
        <p>Signed in as {h(member['email'])}. Email is unverified in this local version. Nothing here is published.</p>
        <form method="post" action="/account/logout">{token_input(token)}<button class="button-quiet">Sign out</button></form>
        {f'<div class="cards">{cards}</div>' if cards else '<p>No business drafts yet.</p>'}""")+panel("JOIN THE DIRECTORY","Register a business",f"""
        <p>Tell us what you offer so the listing can be reviewed and categorized before it goes public.</p>
        <form method="post" action="/account/business">{token_input(token)}<div class="fields">
        <label>Business name<input name="name" maxlength="100" required></label>
        <label>City<select name="market">{markets}</select></label>
        <label>Business type<select name="kind">{kinds}</select></label>
        <label>Official website<input type="url" name="website" maxlength="300" placeholder="https://" required></label>
        </div><label>About this business<textarea name="about" rows="4" maxlength="1500" required></textarea></label>
        <fieldset><legend>Categories (choose at least one)</legend><div class="business-tags">{tags}</div></fieldset>
        <p><button>Save private draft</button></p></form>""")

def review_page(db):
    from myvienna.accounts.profiles import details_html
    def review_photos(row):
        return "".join(f'<img class="draft-photo" alt="Photo {slot}" src="/pilot/business-photo/{h(row["id"])}/{slot}">' for slot in row["slots"])
    cards="".join(f"""<article class="card"><h3>{h(r['name'])}</h3>
      <p>{h(KINDS[r['kind']])} · {h(r['city'])}, {h(r['country'])}</p>{tags_view(r['tags'])}
      <p>{h(r['about'])}</p>{details_html(r)}{review_photos(r)}
      <p><a href="{h(r['website'])}">Website provided by applicant</a></p></article>""" for r in db.review())
    return panel("OPERATOR / PRIVATE","Business review queue",
        '<p><a href="/pilot">Back to operator tools</a>. These listings are not verified or published.</p>'
        +(f'<div class="cards">{cards}</div>' if cards else '<p>No pending listings.</p>'))
