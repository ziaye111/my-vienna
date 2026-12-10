"""Local platform staff grants. Public businesses never acquire a staff role by registering."""
import hashlib
import hmac
import re
import secrets
import threading
from uuid import uuid4

from myvienna.infra.sql import P
from myvienna.accounts.members import canonical_email
from myvienna.web_helpers import h, panel, token_input

ROLES = {"bookings": "Booking coordinator", "intake": "Business intake reviewer"}
SCHEMA = """
CREATE TABLE IF NOT EXISTS staff_invites (
 id uuid PRIMARY KEY, digest text UNIQUE NOT NULL, account uuid NOT NULL REFERENCES member_accounts(id),
 role text NOT NULL CHECK(role IN ('bookings','intake')), expires_at timestamptz NOT NULL,
 used_at timestamptz, canceled_at timestamptz
);
CREATE TABLE IF NOT EXISTS staff_grants (
 account uuid PRIMARY KEY REFERENCES member_accounts(id),
 role text NOT NULL CHECK(role IN ('bookings','intake')), revoked_at timestamptz
);
CREATE TABLE IF NOT EXISTS staff_access_events (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, event_at timestamptz NOT NULL DEFAULT now(),
 action text NOT NULL, actor text NOT NULL, account uuid NOT NULL, role text NOT NULL
);
"""

def csrf(master, namespace, digest):
    return hmac.new(master.encode(), namespace.encode() + b":" + digest, hashlib.sha256).hexdigest()

def allowed(role, method, path):
    if role == "owner":
        return True
    if role == "intake":
        return method == "GET" and (path == "/pilot/business-review" or bool(re.fullmatch(r"/pilot/business-photo/[a-f0-9-]{36}/[1-3]",path)))
    if role == "bookings":
        if method == "GET":
            return path == "/staff/bookings" or bool(re.fullmatch(r"/pilot/request/[^/]+", path))
        return method == "POST" and path in ("/pilot/new", "/pilot/quote")
    return False

class Access:
    def __init__(self, market):
        self.market = market
        self.db = market.store
        self.lock = threading.Lock()
        self.db.query("BEGIN;"+SCHEMA+"COMMIT;")

    def role(self, identity):
        rows = self.market.rows("""SELECT g.role FROM staff_grants g CROSS JOIN p
           WHERE g.account=(p.j->>'id')::uuid AND g.revoked_at IS NULL""", {"id":identity})
        return rows[0]["role"] if rows else None

    def invite(self, email, role):
        if role not in ROLES:
            raise ValueError("Choose a staff role.")
        code = secrets.token_urlsafe(32)
        result = self.db.query(P+""", added AS (
          INSERT INTO staff_invites(id,digest,account,role,expires_at)
          SELECT (p.j->>'id')::uuid,p.j->>'digest',a.id,p.j->>'role',now()+interval '24 hours'
          FROM member_accounts a CROSS JOIN p WHERE a.email=p.j->>'email'
          AND NOT EXISTS (SELECT 1 FROM staff_grants g WHERE g.account=a.id AND g.revoked_at IS NULL)
          RETURNING account,role
        ) INSERT INTO staff_access_events(action,actor,account,role)
          SELECT 'invited','owner',account,role FROM added RETURNING id;""",
          dict(id=str(uuid4()),digest=digest(code),email=canonical_email(email),role=role))
        if not result:
            raise ValueError("The person needs a local account and must not already have staff access.")
        return code

    def accept(self, account, code):
        if not re.fullmatch(r"[A-Za-z0-9_-]{43}",code):
            return False
        return bool(self.db.query(P+""", used AS (
          UPDATE staff_invites i SET used_at=now() FROM p
          WHERE i.digest=p.j->>'digest' AND i.account=(p.j->>'id')::uuid
          AND i.used_at IS NULL AND i.canceled_at IS NULL AND i.expires_at>now()
          RETURNING i.account,i.role
        ), granted AS (
          INSERT INTO staff_grants(account,role) SELECT account,role FROM used
          ON CONFLICT(account) DO UPDATE SET role=excluded.role,revoked_at=NULL
          WHERE staff_grants.revoked_at IS NOT NULL RETURNING account,role
        ) INSERT INTO staff_access_events(action,actor,account,role)
          SELECT 'accepted',account::text,account,role FROM granted RETURNING id;""",
          dict(id=account,digest=digest(code))))

    def change(self, action, id):
        if not re.fullmatch(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}", id):
            return False
        if action == "cancel":
            change = """UPDATE staff_invites i SET canceled_at=now() FROM p
                WHERE i.id=(p.j->>'id')::uuid AND i.used_at IS NULL AND i.canceled_at IS NULL
                RETURNING i.account,i.role"""
        elif action == "revoke":
            # Remove live access and invalidate any other unused invitation for this account.
            change = """UPDATE staff_grants g SET revoked_at=now() FROM p
                WHERE g.account=(p.j->>'id')::uuid AND g.revoked_at IS NULL
                RETURNING g.account,g.role
              ), canceled AS (
                UPDATE staff_invites i SET canceled_at=now() FROM p
                WHERE i.account=(p.j->>'id')::uuid AND i.canceled_at IS NULL AND i.used_at IS NULL
                RETURNING i.id"""
        else:
            return False
        return bool(self.db.query(P+f""", changed AS ({change})
          INSERT INTO staff_access_events(action,actor,account,role)
          SELECT p.j->>'action','owner',changed.account,changed.role FROM changed CROSS JOIN p RETURNING id;""",
          dict(id=id,action=action)))

    def team(self):
        return self.market.rows("""SELECT g.account AS id,a.email,g.role,'active' AS state
          FROM staff_grants g JOIN member_accounts a ON a.id=g.account WHERE g.revoked_at IS NULL
          UNION ALL SELECT i.id,a.email,i.role,'pending' AS state FROM staff_invites i
          JOIN member_accounts a ON a.id=i.account
          WHERE i.used_at IS NULL AND i.canceled_at IS NULL AND i.expires_at>now()
          ORDER BY email,state LIMIT 200""")

    def events(self):
        return self.market.rows("""SELECT e.action,e.role,a.email,to_char(e.event_at AT TIME ZONE 'UTC',
          'YYYY-MM-DD HH24:MI') AS time FROM staff_access_events e JOIN member_accounts a ON a.id=e.account
          ORDER BY e.id DESC LIMIT 50""")

def digest(code):
    return hashlib.sha256(code.encode()).hexdigest()

def owner_page(access, token, notice="", code=""):
    team = []
    for r in access.team():
        action, label = ("revoke", "Revoke access") if r["state"] == "active" else ("cancel", "Cancel invite")
        team.append(f'<li>{h(r["email"])} | {h(ROLES[r["role"]])} | {h(r["state"])}'
                    f'<form method="post" action="/admin/{action}">{token_input(token)}'
                    f'<input type="hidden" name="id" value="{h(r["id"])}"><button>{label}</button></form></li>')
    history = "".join(f'<li>{h(r["time"])} UTC | {h(r["action"])} | {h(r["email"])} | '
                      f'{h(ROLES[r["role"]])}</li>' for r in access.events())
    message = f'<p role="status">{h(notice)}</p>' if notice else ""
    if code:
        message += (f'<p><strong>One-time invitation code:</strong> <code>{h(code)}</code></p>'
                    '<p>Copy it now and share it privately with the intended person. '
                    'It expires in 24 hours and is not shown again. No message was sent.</p>')
    role_choices = "".join(f'<option value="{h(k)}">{h(v)}</option>' for k,v in ROLES.items())
    return panel("OWNER ONLY", "Team access", message+f"""
      <p>Only the platform owner can invite or remove staff. A coordinator can add requests and quotes;
      a reviewer can read submitted business applications. Neither can change owner settings, manage staff,
      edit the venue directory, select an offer, or record referrals.</p>
      <form method="post" action="/admin/invite">{token_input(token)}
      <label>Existing local account email<input name="email" type="email" maxlength="254" required></label>
      <label>Role<select name="role" required>{role_choices}</select></label>
      <button>Create invitation</button></form>
      <h2>Staff and invitations</h2><ul>{"".join(team) or "<li>No active staff or invitations.</li>"}</ul>
      <h2>Access history</h2><ul>{history or "<li>No recorded changes.</li>"}</ul>
      <p><a href="/pilot">Back to owner tools</a></p>""")

def staff_page(role, token, notice=""):
    contents = f'<p role="status">{h(notice)}</p>' if notice else ""
    if role in ROLES:
        href = "/staff/bookings" if role == "bookings" else "/pilot/business-review"
        contents += f'<p>Your role: <strong>{h(ROLES[role])}</strong></p><p><a href="{href}">Open your workspace</a></p>'
    else:
        contents += f"""<p>Staff access requires a private invitation from the platform owner.
        Sign in to the local account the owner invited.</p>
        <form method="post" action="/staff/accept">{token_input(token)}
        <label>Invitation code<input name="code" maxlength="43" autocomplete="off" required></label>
        <button>Accept invitation</button></form>"""
    return panel("STAFF", "Staff workspace", contents+'<p><a href="/account">My account</a></p>')
