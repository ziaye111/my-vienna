from datetime import date, timedelta
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from myvienna.paths import PROJECT_ROOT
import re
import secrets
from urllib.parse import parse_qs, urlencode, urlsplit

from myvienna.booking.planner import OCCASIONS, Plan
from myvienna.infra.requests_store import RequestStore, STATUSES
from myvienna.booking.venues import PHOTOGRAPHY, compare
from myvienna.booking.marketplace import Marketplace
from myvienna.booking import pilot_ui
from myvienna.discovery import discovery
from myvienna.catalog import referrals
from myvienna.catalog import venue_connectivity
from myvienna.catalog import place_profiles
from myvienna.guide import city_guide
from myvienna.accounts import operator_auth
from myvienna.accounts import members
from myvienna.accounts import staff_access, profiles
from myvienna.discovery import recommendations
from myvienna.web import locale_ui
from myvienna.discovery import intent_search
from myvienna.guide import trip_ui

ROOT = PROJECT_ROOT
PORT = int(os.environ.get("MYVIENNA_PORT", "8765"))
TOKEN = secrets.token_urlsafe(24)
REF = re.compile(r"MV-[0-9A-F]{12}")

def h(value):
    return escape(str(value), quote=True)

def euro(cents):
    return f"€{cents / 100:,.2f}" if cents % 100 else f"€{cents // 100:,}"

def layout(content):
    lang=locale_ui.LOCALE.get()
    return locale_ui.localize(f"""<!doctype html><html lang="{lang}"><head><meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>My Vienna | Group dining</title><link rel="stylesheet" href="/style.css"></head>
    <body><a class="skip-link" href="#main">Skip to content</a><header class="site-header"><nav aria-label="Main navigation">
    <a class="wordmark" href="/"><span aria-hidden="true">MV</span>My Vienna</a>
    <div class="top-links"><a href="/discover">Discover venues</a><a href="/plan">Collections</a><a href="/for-you">For you</a><a href="/shortlist">Shortlist</a><a href="/account">Sign in</a></div>
    </nav></header>
    <main id="main"><div class="utility-bar"><div><a href="/account/register">Register your business</a></div>{locale_ui.selector(TOKEN)}</div>{content}</main>
    <footer class="site-footer"><p>Local prototype · No reservations or payments</p><p><a href="/staff">Staff</a> <a href="/pilot">Owner console</a></p></footer></body></html>""")

def planner(plan=None, error=""):
    day = date.today()
    sat = day + timedelta(days=(5 - day.weekday()) % 7 or 7)
    plan = plan or Plan(OCCASIONS[0], sat, 16, 80000, True)
    options = "".join(f'<option {"selected" if x == plan.occasion else ""}>{h(x)}</option>' for x in OCCASIONS)
    return f"""<section class="hero"><p class="label">VIENNA / GROUP DINING</p>
    <h1>A good night starts at the table.</h1><p>Compare the full cost of a group dinner before you commit.</p>
    <span class="pill">LOCAL DEMO · SAMPLE VENUES</span></section>
    <section class="panel"><h2>Plan a group dinner</h2><p>The form starts with a 16-person, €800 example.</p>
    {f'<p role="alert" class="error">{h(error)}</p>' if error else ''}
    <form action="/offers" method="get"><div class="fields">
    <label>Occasion<select name="occasion">{options}</select></label>
    <label>Date<input type="date" name="date" value="{plan.date}" min="{day}" required></label>
    <label>Guests<input type="number" name="guests" value="{plan.guests}" min="8" max="60" required></label>
    <label>Total budget (€)<input type="number" name="budget" value="{plan.budget / 100:.2f}" min="1" max="100000" step=".01" required></label>
    </div><label class="check"><input type="checkbox" name="drinks" value="1" {"checked" if plan.drinks else ""}> Budget includes drinks</label>
    <button>Compare sample offers</button></form></section>"""

def inputs(plan):
    fields = dict(occasion=plan.occasion, date=plan.date, guests=plan.guests,
                  budget=f"{plan.budget / 100:.2f}", drinks=int(plan.drinks), token=TOKEN)
    return "".join(f'<input type="hidden" name="{key}" value="{h(value)}">' for key, value in fields.items())

def cards(plan):
    out = f"""<section class="panel"><p class="label">SAMPLE OFFERS</p><h2>Compare venues</h2>
    <p>{h(plan.occasion)} · {plan.guests} guests · {plan.date} · {euro(plan.budget)} budget</p>
    <p>These are fictional quotes. Saving an offer won’t contact a restaurant.</p><div class="cards">"""
    quotes = compare(plan.guests, plan.budget, plan.drinks)
    for v in quotes:
        group_price = euro(v["total"]) + ("" if v["includes_drink"] else " before drinks")
        drinks = "One per guest included; extras separate" if v["includes_drink"] else "Charged by the venue"
        over = v["total"] + PHOTOGRAPHY - plan.budget
        photo = f'{euro(over)} over budget' if over > 0 else "at or below budget before any additional drinks"
        out += f"""<article class="card"><span class="pill">{h(v['budget_status'])}</span>
        <h3>{h(v['name'])}</h3><p>{h(v['district'])}</p>
        <dl><dt>Group price</dt><dd>{group_price}</dd><dt>Drinks</dt><dd>{drinks}</dd>
        <dt>Required charges</dt><dd>{euro(v['fee'])} included</dd><dt>Upfront</dt>
        <dd>{euro(v['deposit'])} deposit, credited to the bill</dd>
        <dt>Availability</dt><dd>{h(v['availability'])}</dd></dl>
        <form action="/requests" method="post">{inputs(plan)}
        <input type="hidden" name="venue" value="{h(v['id'])}">
        <label class="check"><input type="checkbox" name="photo" value="1"> Add sample photography (+€120)</label>
        <p class="fine">With photography: {euro(v['total'] + PHOTOGRAPHY)} ({photo}).</p>
        <button>Save demo request</button></form></article>"""
    return out + "</div></section>"

def saved(rows, notice=""):
    out = f"""<section class="panel"><p class="label">LOCAL DATABASE</p><h1>Saved requests</h1>
    <p>These requests are saved to PostgreSQL on this PC. Status changes are simulations.</p>
    {f'<p role="status">{h(notice)}</p>' if notice else ''}"""
    if not rows:
        out += '<p>No requests yet. <a href="/">Try the 16-person example</a>.</p>'
    for row in rows:
        total = row["quote_total"] + (PHOTOGRAPHY if row["photography"] else 0)
        out += f"""<article class="saved"><span class="pill">{h(row['status'])}</span>
        <h3>{h(row['venue_name'])}</h3><p>{h(row['ref'])} · {h(row['occasion'])} · {row['guests']} guests · {h(row['dinner_date'])}</p>
        <p>{euro(total)}{" before drinks" if not row['includes_drink'] else " with one drink per guest"}{" · includes photography estimate" if row['photography'] else ""} · {euro(row['deposit'])} venue deposit</p>"""
        status = row["status"]
        if status in STATUSES[:-1]:
            next_status = STATUSES[STATUSES.index(status) + 1]
            out += f"""<form action="/advance" method="post">
            <input type="hidden" name="token" value="{TOKEN}">
            <input type="hidden" name="ref" value="{h(row['ref'])}">
            <input type="hidden" name="expected" value="{h(status)}">
            <button type="submit">Simulate: {h(next_status)}</button></form>"""
        out += "</article>"
    return out + "</section>"

class Handler(BaseHTTPRequestHandler):
    server_version = "MyViennaLocal"
    sys_version = ""

    def setup(self):
        super().setup()
        self.connection.settimeout(12)

    def log_request(self, code="-", size="-"):
        # Log only the route family, not query strings, tokens, or request details.
        path = self.path.partition("?")[0].split("/")
        route = path[1] if len(path)>1 and path[1] in ("pilot","discover","referrals","places","venue-photo","shortlist","operator","account","staff","admin","for-you","demo","requests","offers","style.css") else ""
        self.log_message("%s /%s %s", self.command, route, code)

    def respond(self, status, body, kind="text/html; charset=utf-8"):
        payload = body.encode() if isinstance(body, str) else body
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Permissions-Policy", "geolocation=(), microphone=(), camera=()")
        editor=self.path.partition("?")[0]=="/account/business-profile"
        scripts="; script-src 'self'; connect-src 'self'" if editor else ""
        self.send_header("Content-Security-Policy", "default-src 'none'; img-src 'self'; style-src 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'"+scripts)
        self.end_headers()
        self.wfile.write(payload)

    def valid_host(self):
        return self.headers.get("Host", "") in (f"127.0.0.1:{PORT}", f"localhost:{PORT}")

    def redirect_to(self,path,cookie_value=None,member_cookie=None,language=None):
        self.send_response(303)
        self.send_header("Location",path)
        if cookie_value is not None:
            self.send_header("Set-Cookie",operator_auth.cookie(cookie_value))
        if member_cookie is not None:
            self.send_header("Set-Cookie",members.cookie(member_cookie))
        if language is not None:
            self.send_header("Set-Cookie",f"mv_language={language}; Path=/; HttpOnly; SameSite=Strict; Max-Age=15552000")
        self.send_header("Cache-Control","no-store")
        self.send_header("Content-Length","0")
        self.end_headers()

    def operator_allowed(self):
        return self.server.operator.allowed(self.headers.get("Cookie"))

    def referral_token(self):
        raw = self.headers.get("Cookie")
        return (self.form_token("owner",self.server.operator.cookie_hash(raw))
                if self.server.operator.allowed(raw) else None)

    def credentials(self):
        raw = self.headers.get("Cookie")
        if self.server.operator.allowed(raw):
            return "owner", self.form_token("owner", self.server.operator.cookie_hash(raw))
        member = self.server.members.session(raw)
        if member:
            return self.server.access.role(member["id"]), self.form_token("member", self.server.members.key(raw))
        return None, None

    def form_token(self, kind, key):
        return staff_access.csrf(TOKEN,kind,key)

    def access_denied(self):
        return self.respond(403,layout(pilot_ui.panel("ACCESS RESTRICTED","Not available for your role",
            '<p><a href="/staff">Staff workspace</a> or <a href="/pilot">owner sign-in</a>.</p>')))

    def operator_login(self,status=401,problem=""):
        self.respond(status,layout(operator_auth.login_page(TOKEN,problem,bool(self.server.operator.verifier()))))

    def do_GET(self):
        if not self.valid_host():
            return self.respond(403, "Local access only.", "text/plain")
        url = urlsplit(self.path)
        locale_ui.select_locale(self.headers.get("Cookie"),self.headers.get("Accept-Language"),url.path)
        try:
            q = {k:v[-1] for k,v in parse_qs(url.query, max_num_fields=16).items()} if len(url.query) < 4096 else {}
        except ValueError:
            return self.respond(400, "Invalid query.", "text/plain")
        try:
            role, secure_token = None, TOKEN
            if operator_auth.private(url.path) or (url.path=="/discover" and q.get("reuse")):
                role, secure_token = self.credentials()
                if not staff_access.allowed(role,"GET",url.path):
                    return self.access_denied() if secure_token else self.operator_login()
            if url.path == "/admin":
                metrics=self.server.intent_counts.snapshot()
                rows="".join(f"<li>{h(discovery.CATEGORIES[k][0] if k in discovery.CATEGORIES else k)}: {v}</li>"
                             for k,v in sorted(metrics.items()))
                monitoring=pilot_ui.panel("LOCAL MONITORING","Plain-language search",
                    "<p>Counts since server startup. No search phrases are stored.</p><ul>"+
                    (rows or "<li>No plain-language searches yet.</li>")+"</ul>")
                self.respond(200,layout(staff_access.owner_page(self.server.access,secure_token)+monitoring))
            elif url.path == "/staff":
                raw = self.headers.get("Cookie")
                member = self.server.members.session(raw)
                if not member:
                    self.respond(200,layout(pilot_ui.panel("STAFF","Staff workspace",
                        '<p><a href="/account/login">Sign in with your invited account</a>, then return here.</p>')))
                else:
                    self.respond(200,layout(staff_access.staff_page(self.server.access.role(member["id"]),
                        self.form_token("member",self.server.members.key(raw)))))
            elif url.path == "/staff/bookings":
                self.respond(200,layout('<p><a href="/staff">Staff workspace</a></p>'+
                    pilot_ui.home(self.server.market,secure_token,owner=role=="owner")))
            elif url.path == "/":
                self.respond(200,layout(city_guide.home(self.server.guide,TOKEN)))
            elif url.path in ("/account","/account/login","/account/register"):
                member=self.server.members.session(self.headers.get("Cookie"))
                content=members.dashboard(self.server.members,member,TOKEN) if member else members.form(TOKEN,url.path=="/account/register")
                self.respond(200,layout(content))
            elif url.path == "/profile.js":
                self.respond(200,(ROOT/"profile.js").read_bytes(),"text/javascript; charset=utf-8")
            elif url.path == "/account/business-profile":
                raw=self.headers.get("Cookie")
                member=self.server.members.session(raw)
                if not member:
                    return self.redirect_to("/account/login")
                row=self.server.profiles.get(member["id"],q.get("id",""))
                if not row:
                    return self.respond(404,"Business profile not found.","text/plain")
                return self.respond(200,layout(profiles.editor(row,self.form_token("member",self.server.members.key(raw)))))
            elif (photo:=profiles.PHOTO_RE.fullmatch(url.path)):
                member=self.server.members.session(self.headers.get("Cookie"))
                image=self.server.profiles.read(member["id"],*photo.groups()) if member else None
                return self.respond(200,image,"image/png") if image else self.respond(404,"Photo not found.","text/plain")
            elif (photo:=profiles.REVIEW_RE.fullmatch(url.path)):
                image=self.server.profiles.read(None,*photo.groups(),review=True)
                return self.respond(200,image,"image/png") if image else self.respond(404,"Photo not found.","text/plain")
            elif url.path == "/pilot/business-review":
                self.respond(200,layout(members.review_page(self.server.members)))
            elif url.path == "/for-you":
                raw = self.headers.get("Cookie")
                member = self.server.members.session(raw)
                token = self.form_token("member",self.server.members.key(raw)) if member else None
                self.respond(200,layout(recommendations.page(self.server.recommendations,member,token,q.get("city"))))
            elif url.path == "/plan":
                page=trip_ui.plan(self.server.referrals,q.get("style"))
                self.respond(200 if page else 404,layout(page or '<p>Collection not found. <a href="/plan">All collections</a>.</p>'))
            elif url.path == "/compare":
                status,page=trip_ui.compare(self.server.referrals,q)
                self.respond(status,layout(page))
            elif url.path == "/shortlist":
                self.respond(200, layout(city_guide.shortlist(self.server.guide,TOKEN)))
            elif url.path.startswith("/venue-photo/"):
                name=url.path.removeprefix("/venue-photo/")
                if name not in place_profiles.FILES:
                    return self.respond(404,"Photo not found.","text/plain")
                photo=place_profiles.PHOTO_DIR/name
                if not photo.is_file():
                    return self.respond(404,"Photo not found.","text/plain")
                self.respond(200,photo.read_bytes(),"image/jpeg")
            elif url.path.startswith("/places/"):
                id=url.path.removeprefix("/places/")
                row=self.server.referrals.profile(id) if len(id)<=80 and place_profiles.SLUG.fullmatch(id) else None
                page = (place_profiles.page(row,TOKEN,self.referral_token(),q.get("photo"))+pilot_ui.panel("PLAN YOUR VISIT","Shortlist",
                    '<div class="profile-actions">'+city_guide.save_button(id,TOKEN,self.server.guide.contains(id))+
                    '<a class="button-quiet" href="'+h(trip_ui.compare_link([id]))+'">Compare places</a></div>')) if row else "<p>Place not found.</p>"
                if row:
                    related = recommendations.related(self.server.referrals.venues(row["market"],"all"),row)
                    if related:
                        page += pilot_ui.panel("MORE TO EXPLORE","Similar places",recommendations.cards(related,"Also fits {}."))
                self.respond(200 if row else 404,layout(page))
            elif url.path == "/referrals":
                self.respond(200, layout(referrals.index(self.server.referrals)))
            elif url.path.startswith("/referrals/"):
                ref = url.path.rsplit("/", 1)[-1]
                page = referrals.detail(self.server.referrals,ref,secure_token) if referrals.REF.fullmatch(ref) else None
                self.respond(200 if page else 404,layout(page or "<p>Referral not found.</p>"))
            elif url.path == "/discover":
                data = None
                if q.get("reuse"):
                    try:
                        rows = self.server.discovery.history(limit=1,one=q["reuse"])
                        data = rows[0] if rows else None
                    except ValueError:
                        return self.respond(400, "Invalid search reference.", "text/plain")
                self.respond(200, layout(discovery.page(self.server.discovery,TOKEN,data,referral_token=self.referral_token())))
            elif url.path == "/discover/history":
                try:
                    page = discovery.history_page(self.server.discovery,q.get("before"))
                except ValueError:
                    return self.respond(400, "Invalid search reference.", "text/plain")
                self.respond(200, layout(page))
            elif url.path == "/demo":
                self.respond(200, layout(planner()))
            elif url.path == "/pilot":
                nav='<section class="panel"><div class="profile-actions"><a href="/admin">Team access</a><a href="/discover/history">Search history</a><a href="/referrals">Referrals</a><a href="/pilot/business-review">Business review queue</a><a href="/requests">Fictional demo requests</a><a href="/demo">Fictional demo</a><form method="post" action="/operator/logout">'+pilot_ui.token_input(secure_token)+'<button>Sign out</button></form></div></section>'
                self.respond(200, layout(nav+pilot_ui.home(self.server.market,secure_token)))
            elif url.path == "/pilot/setup":
                self.respond(200, layout(pilot_ui.setup(self.server.market, secure_token)))
            elif url.path.startswith("/pilot/request/"):
                ref = url.path.rsplit("/", 1)[-1]
                page = pilot_ui.details(self.server.market, ref, secure_token, owner=role=="owner") if pilot_ui.REF.fullmatch(ref) else None
                self.respond(200 if page else 404, layout(page or "<p>Request not found.</p>"))
            elif url.path == "/offers":
                try:
                    plan = Plan.from_form(q)
                except ValueError as exc:
                    return self.respond(400, layout(planner(error=str(exc))))
                self.respond(200, layout(cards(plan) + planner(plan)))
            elif url.path == "/requests":
                ref = q.get("saved", "")
                notice = "Demo request saved: " + ref if REF.fullmatch(ref) else ""
                if q.get("changed") == "1":
                    notice = "Demo status updated."
                self.respond(200, layout(saved(self.server.store.list(), notice)))
            elif url.path == "/style.css":
                self.respond(200, (ROOT / "style.css").read_bytes(), "text/css; charset=utf-8")
            else:
                self.respond(404, "Not found.", "text/plain")
        except RuntimeError:
            self.respond(503, layout("<p>The local PostgreSQL connection is unavailable. Restart this project’s database.</p>"))

    def upload_business_photo(self,photo):
        raw=self.headers.get("Cookie")
        member=self.server.members.session(raw)
        if not member:
            return self.respond(401,"Sign in to edit a business profile.","text/plain")
        token=self.headers.get("X-Form-Token","").encode()
        expected=self.form_token("member",self.server.members.key(raw)).encode()
        if not secrets.compare_digest(token,expected):
            return self.respond(403,"Reload the profile first.","text/plain")
        if self.headers.get_content_type()!="application/octet-stream" or self.headers.get("Transfer-Encoding"):
            return self.respond(415,"Unsupported photo input.","text/plain")
        try:
            n=int(self.headers.get("Content-Length","0"))
            if not 8<n<=profiles.MAX_BODY:
                return self.respond(413,"Photo is too large or empty.","text/plain")
            stored=self.server.profiles.upload(member["id"],*photo,self.rfile.read(n))
            return self.respond(200 if stored else 404,"Saved" if stored else "Editable draft not found.","text/plain")
        except (ValueError,TimeoutError):
            return self.respond(400,"Photo data could not be read.","text/plain")
        except RuntimeError:
            return self.respond(503,"Photo was not saved.","text/plain")

    def do_POST(self):
        if not self.valid_host():
            return self.respond(403, "Local access only.", "text/plain")
        locale_ui.select_locale(self.headers.get("Cookie"),self.headers.get("Accept-Language"),self.path)
        origin = self.headers.get("Origin")
        fetch_site = self.headers.get("Sec-Fetch-Site")
        same_local = origin == "http://" + self.headers["Host"]
        # Chromium may send an opaque Origin with no-referrer; require a browser's
        # same-origin signal in that case, as well as the per-process form token.
        opaque_local_form = origin == "null" and fetch_site == "same-origin"
        if fetch_site in ("cross-site","same-site") or (origin and not (same_local or opaque_local_form)):
            return self.respond(403, "Use the local app to submit this form.", "text/plain")
        if (photo:=profiles.PHOTO_RE.fullmatch(self.path)):
            return self.upload_business_photo(photo.groups())
        if self.headers.get_content_type() != "application/x-www-form-urlencoded":
            return self.respond(415, "Unsupported input.", "text/plain")
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 8192:
                raise ValueError("Invalid request size.")
            q = {k:v[-1] for k,v in parse_qs(self.rfile.read(size).decode(), max_num_fields=20).items()}
            expected = TOKEN
            role = None
            raw = self.headers.get("Cookie")
            if self.path in ("/staff/accept","/for-you/settings","/account/business-details","/account/remove-business-photo"):
                member = self.server.members.session(raw)
                if not member:
                    return self.respond(401,layout('<p><a href="/account/login">Sign in to accept.</a></p>'))
                expected = self.form_token("member",self.server.members.key(raw))
            elif operator_auth.private(self.path) or self.path == "/operator/logout":
                role, expected = self.credentials()
                if not staff_access.allowed(role,"POST",self.path):
                    return self.access_denied() if expected else self.operator_login()
            if not secrets.compare_digest(q.get("token", "").encode(), expected.encode()):
                return self.respond(403, "Reload the page and try again.", "text/plain")
            if self.path == "/language":
                lang=q.get("lang","")
                if lang not in locale_ui.LANGS:
                    return self.respond(400,"Unsupported language.","text/plain")
                return self.redirect_to(locale_ui.safe_return(q.get("next","")),language=lang)
            if self.path == "/for-you/settings":
                self.server.recommendations.configure(member["id"],q.get("choice",""))
                return self.redirect_to("/for-you")
            if self.path == "/staff/accept":
                with self.server.access.lock:
                    current = self.server.members.session(raw)
                    if not current or not self.server.access.accept(current["id"],q.get("code","").strip()):
                        return self.respond(400,layout(staff_access.staff_page(
                            self.server.access.role(member["id"]),expected,"Invitation not available.")))
                    self.server.members.invalidate_account_sessions(current["id"])
                    session = self.server.members.new_session(current["id"], current["email"])
                return self.redirect_to("/staff",member_cookie=session)
            if self.path in ("/admin/invite","/admin/cancel","/admin/revoke"):
                code = ""
                try:
                    with self.server.access.lock:
                        if not self.operator_allowed():
                            return self.access_denied()
                        if self.path == "/admin/invite":
                            code = self.server.access.invite(q.get("email",""),q.get("role",""))
                            note = "Invitation created."
                        elif self.server.access.change(self.path.rsplit("/",1)[1],q.get("id","")):
                            note = "Access settings updated."
                        else:
                            raise ValueError("This record is no longer active.")
                except ValueError as exc:
                    return self.respond(400,layout(staff_access.owner_page(self.server.access,expected,str(exc))))
                if not code:
                    return self.redirect_to("/admin")
                return self.respond(200,layout(staff_access.owner_page(self.server.access,expected,note,code)))
            if self.path.startswith("/account/"):
                try:
                    if self.path=="/account/register":
                        password=q.get("password","")
                        if password!=q.get("confirm",""):
                            raise ValueError("The passphrases do not match.")
                        session=self.server.members.register(q.get("email",""),password)
                        return self.redirect_to("/account",member_cookie=session)
                    if self.path=="/account/login":
                        session=self.server.members.login(q.get("email",""),q.get("password",""))
                        return self.redirect_to("/account",member_cookie=session)
                    if self.path=="/account/logout":
                        self.server.members.logout(self.headers.get("Cookie"))
                        return self.redirect_to("/",member_cookie="")
                    member=self.server.members.session(self.headers.get("Cookie"))
                    if not member:
                        return self.respond(401,layout(members.form(TOKEN,error="Sign in to manage business listings.")))
                    if self.path in ("/account/business-details","/account/remove-business-photo"):
                        id=q.get("id","")
                        ok=(self.server.profiles.save(member["id"],id,q) if self.path=="/account/business-details"
                            else self.server.profiles.remove(member["id"],id,q.get("slot","")))
                        if not ok:
                            return self.respond(404,"Editable profile or photo not found.","text/plain")
                        return self.redirect_to("/account/business-profile?id="+id)
                    if self.path=="/account/business":
                        self.server.members.create_business(member["id"],q)
                        return self.redirect_to("/account")
                    if self.path=="/account/submit-business":
                        if not self.server.members.submit(member["id"],q.get("id","")):
                            self.respond(404,layout("<p>Draft not found or already submitted.</p>"))
                            return
                        return self.redirect_to("/account")
                    return self.respond(404,"Not found.","text/plain")
                except ValueError as exc:
                    if self.path in ("/account/register","/account/login"):
                        return self.respond(400,layout(members.form(TOKEN,self.path=="/account/register",str(exc))))
                    return self.respond(400,layout("<p role='alert'>"+h(str(exc))+'</p><p><a href="/account">Back to your account</a></p>'))
            if self.path == "/operator/login":
                session,error=self.server.operator.login(q.get("password",""))
                return self.redirect_to("/pilot",session) if session else self.operator_login(401,error)
            if self.path == "/operator/logout":
                self.server.operator.logout(self.headers.get("Cookie"))
                return self.redirect_to("/","")
            if self.path == "/discover/check-site":
                venue,status,title=venue_connectivity.check_venue(q.get("venue",""))
                message=f"HTTP {status} from the venue website." if status else "The venue website could not be reached from this PC."
                if status and 300<=status<400:
                    message+=" The app did not follow its redirect."
                page_title=f"<p>Page title: {h(title)}</p>" if title else ""
                return self.respond(200,layout(pilot_ui.panel("LIVE WEBSITE CHECK",venue["name"],
                    "<p>"+h(message)+"</p>"+page_title+'<p>This does not show availability or Google ratings.</p><p><a href="/discover">Back to Discover</a></p>')))
            if self.path in ("/discover/search","/discover/interpret"):
                intent=focus=district=None
                if self.path == "/discover/interpret":
                    phrase=q.get("phrase","")
                    category=intent_search.categorize(phrase)
                    market=q.get("market","vienna-at")
                    focus,district=intent_search.constraints(phrase) if market=="vienna-at" else (None,None)
                    if focus:
                        category=None
                    self.server.intent_counts.record(category or ("place or district" if focus or district else None))
                    q=dict(market=market,source="directory",category=category or "all")
                    if not (category or focus or district):
                        return self.respond(200,layout(discovery.page(self.server.discovery,TOKEN,q,
                            intent="No clear match. Choose a category below.")))
                    intent=("Matching places" if focus else discovery.CATEGORIES[category][0] if category else "Matching district")
                result = self.server.discovery.perform(q,focus,district)
                member = self.server.members.session(raw)
                if member and result["outcome"]=="results":
                    self.server.recommendations.observe(member["id"],result["market"]["id"],result["category"])
                return self.respond(200, layout(discovery.page(self.server.discovery,TOKEN,q,result,self.referral_token(),intent=intent)))
            if self.path == "/shortlist/update":
                id=q.get("id","")
                self.server.guide.toggle(id,q.get("action",""))
                redirect="/shortlist" if q.get("return_to")=="shortlist" else "/places/"+id
            elif self.path == "/referrals/issue":
                ref=self.server.referrals.issue(q.get("venue",""))
                if not ref:
                    raise ValueError("Choose a verified venue.")
                redirect="/referrals/"+ref
            elif self.path == "/referrals/record":
                ref=self.server.referrals.record(q.get("code",""),q.get("order","").strip().upper())
                redirect="/referrals/"+ref
            elif self.path.startswith("/pilot/"):
                if role == "bookings":
                    with self.server.access.lock:
                        checked_role, checked_token = self.credentials()
                        if checked_role != role or checked_token != expected:
                            return self.access_denied()
                        redirect = pilot_ui.submit(self.server.market, self.path, q)
                else:
                    redirect = pilot_ui.submit(self.server.market, self.path, q)
                if redirect is None:
                    return self.respond(404, "Not found.", "text/plain")
            elif self.path == "/requests":
                plan = Plan.from_form(q)
                quote = next((v for v in compare(plan.guests, plan.budget, plan.drinks) if v["id"] == q.get("venue")), None)
                if quote is None:
                    raise ValueError("Choose a sample venue for this group size.")
                ref = self.server.store.save(plan, quote, q.get("photo") == "1")
                redirect = "/requests?" + urlencode(dict(saved=ref))
            elif self.path == "/advance":
                ref = q.get("ref", "")
                if not REF.fullmatch(ref) or not self.server.store.advance(ref, q.get("expected")):
                    return self.respond(409, layout('<p>Request changed. <a href="/requests">Reload saved requests</a>.</p>'))
                redirect = "/requests?changed=1"
            else:
                return self.respond(404, "Not found.", "text/plain")
            self.send_response(303)
            self.send_header("Location", redirect)
            self.send_header("Content-Length", "0")
            self.end_headers()
        except ValueError as exc:
            if self.path.startswith("/discover/"):
                self.respond(400, layout("<p role='alert'>" + h(str(exc)) + '</p><p><a href="/discover">Back to search</a></p>'))
            elif self.path.startswith("/referrals/"):
                self.respond(400,layout("<p role='alert'>" + h(str(exc)) + '</p><p><a href="/referrals">Back to referrals</a></p>'))
            elif self.path.startswith("/pilot/"):
                self.respond(400, layout("<p role='alert' class='error'>" + h(str(exc)) +
                    '</p><p><a href="/pilot">Back to pilot</a> · <a href="/pilot/setup">Manage cities and venues</a></p>'))
            else:
                self.respond(400, layout(planner(error=str(exc))))
        except RuntimeError:
            self.respond(503, layout("<p>The local PostgreSQL write failed. The request was not confirmed.</p>"))

def main():
    with ThreadingHTTPServer(("127.0.0.1", PORT), Handler) as httpd:
        httpd.store = RequestStore()
        httpd.market = Marketplace(httpd.store)
        httpd.referrals = referrals.Referrals(httpd.market)
        httpd.discovery = discovery.Discovery(httpd.market,httpd.referrals)
        httpd.guide = city_guide.Guide(httpd.referrals)
        httpd.operator = operator_auth.Operator()
        httpd.members = members.Members(httpd.market)
        httpd.profiles = profiles.Profiles(httpd.market)
        httpd.access = staff_access.Access(httpd.market)
        httpd.recommendations = recommendations.Recommendations(httpd.market,httpd.referrals)
        httpd.intent_counts = intent_search.Counters()
        print(f"My Vienna: http://127.0.0.1:{PORT}/", flush=True)
        httpd.serve_forever()
