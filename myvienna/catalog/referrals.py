"""Local venue catalog and tamper-evident referral tracking; not payment verification."""
import hmac
import os
from pathlib import Path
import re
import secrets
from uuid import uuid4

from myvienna.infra.sql import P
from myvienna.web_helpers import h, panel, token_input
from myvienna.catalog import place_profiles

CATALOG = (
    dict(id="sperling-augarten",name="Sperling im Augarten",area="Vienna, 2nd district",
         description="Group reservations in the Augarten.",
         url="https://www.sperling.wien/informationengruppenreservierungen?lang=en"),
    dict(id="labstelle-vienna",name="Labstelle Vienna",area="Vienna, 1st district",
         description="Group menus and reservation conditions.",
         url="https://www.labstelle.at/en/reservation-terms/"),
    dict(id="seven-north-vienna",name="Seven North Vienna",area="Vienna, 7th district",
         description="Group dining menu in Neubau.",url="https://sevennorthrestaurant.com/en/vienna/")
) + place_profiles.ADD_VENUES
SCHEMA = """
CREATE TABLE IF NOT EXISTS verified_venue_catalog (
 id text PRIMARY KEY, market text NOT NULL REFERENCES pilot_markets(id),
 category text NOT NULL, name text NOT NULL, area text NOT NULL,
 description text NOT NULL, website text NOT NULL, saved_at timestamptz NOT NULL DEFAULT now(),
 source_type text NOT NULL DEFAULT 'venue_website' CHECK(source_type='venue_website')
);
CREATE TABLE IF NOT EXISTS venue_referrals (
 id uuid PRIMARY KEY, venue_id text NOT NULL REFERENCES verified_venue_catalog(id),
 created_at timestamptz NOT NULL DEFAULT now(), expires_epoch bigint NOT NULL,
 state text NOT NULL DEFAULT 'issued' CHECK (state IN ('issued','operator_reported')),
 source text NOT NULL DEFAULT 'my_vienna_web' CHECK (source='my_vienna_web'),
 external_order text, recorded_at timestamptz,
 CHECK ((state='issued' AND external_order IS NULL AND recorded_at IS NULL)
        OR (state='operator_reported' AND external_order IS NOT NULL AND recorded_at IS NOT NULL)),
 UNIQUE (venue_id,external_order)
);
CREATE INDEX IF NOT EXISTS venue_referrals_recent ON venue_referrals (created_at DESC,id);
"""
TOKEN = re.compile(r"mv1\.([0-9a-f]{32})\.([0-9a-f]{64})")
REF = re.compile(r"[0-9a-f]{32}")
ORDER = re.compile(r"[A-Z0-9][A-Z0-9._/-]{2,63}")

def read_key(root):
    path=root/"referral-hmac.key"
    try:
        # Protected folder provisioned for the local PostgreSQL cluster.
        with path.open("xb") as file:
            file.write(secrets.token_bytes(32))
    except FileExistsError:
        pass
    key=path.read_bytes()
    if len(key)!=32:
        raise RuntimeError("The local referral signing key is not available.")
    return key

class Referrals:
    def __init__(self,market):
        self.market=market
        self.db=market.store
        self.key=read_key(Path(os.environ["LOCALAPPDATA"])/"MyViennaPg18")
        self.db.query(SCHEMA)
        for v in CATALOG:
            self.db.query(P+""" INSERT INTO verified_venue_catalog
                (id,market,category,name,area,description,website)
                SELECT j->>'id','vienna-at',COALESCE(j->>'category','dining'),j->>'name',j->>'area',j->>'description',j->>'url' FROM p
                ON CONFLICT(id) DO NOTHING;""",v)
        place_profiles.seed_tags(self.db)

    def venues(self, market="vienna-at", category="dining"):
        return self.market.rows("""SELECT v.id,v.category,v.name,v.area,v.description,v.website AS url,
            (SELECT COALESCE(json_agg(t.tag ORDER BY t.tag),'[]'::json) FROM verified_venue_tags t WHERE t.venue_id=v.id) AS tags
            FROM verified_venue_catalog v CROSS JOIN p
            WHERE v.market=p.j->>'market' AND (p.j->>'category'='all'
              OR v.category=p.j->>'category'
              OR EXISTS(SELECT 1 FROM verified_venue_tags t WHERE t.venue_id=v.id AND t.tag=p.j->>'category'))
            ORDER BY v.name""",dict(market=market,category=category))

    def profile(self, id):
        rows=self.market.rows("""SELECT v.id,v.market,v.category,v.name,v.area,v.description,v.website AS url,
            (SELECT COALESCE(json_agg(t.tag ORDER BY t.tag),'[]'::json) FROM verified_venue_tags t WHERE t.venue_id=v.id) AS tags
            FROM verified_venue_catalog v CROSS JOIN p WHERE v.id=p.j->>'id'""",dict(id=id))
        return rows[0] if rows else None

    def issue(self, venue_id):
        return self.db.query(P+"""INSERT INTO venue_referrals(id,venue_id,expires_epoch)
            SELECT (j->>'id')::uuid,v.id,extract(epoch from (statement_timestamp()+interval '90 days'))::bigint
            FROM p JOIN verified_venue_catalog v ON v.id=p.j->>'venue' AND v.category<>'views'
            RETURNING replace(id::text,'-','');""",dict(id=uuid4().hex,venue=venue_id))

    def get(self,ref):
        rows=self.market.rows("""SELECT r.*,v.name,v.website,
              r.expires_epoch>=extract(epoch from statement_timestamp()) AS active
              FROM venue_referrals r JOIN verified_venue_catalog v ON v.id=r.venue_id CROSS JOIN p
              WHERE r.id=(p.j->>'id')::uuid""",{"id":ref})
        return rows[0] if rows else None

    def recent(self):
        return self.market.rows("""SELECT r.id,r.created_at,r.state,v.name
             FROM venue_referrals r JOIN verified_venue_catalog v ON v.id=r.venue_id
             ORDER BY r.created_at DESC LIMIT 50""")

    def code(self,row):
        ref=row["id"].replace("-","")
        msg=f"myvienna:referral:v1:{ref}:{row['venue_id']}:{row['expires_epoch']}".encode("ascii")
        return "mv1."+ref+"."+hmac.digest(self.key,msg,"sha256").hex()

    def record(self,code,order):
        match=TOKEN.fullmatch(code)
        if not match:
            raise ValueError("Enter a valid signed referral code.")
        ref=match[1]
        row=self.get(ref)
        if not row or not hmac.compare_digest(self.code(row),code) or not row["active"]:
            raise ValueError("Referral code is invalid or expired.")
        if not ORDER.fullmatch(order):
            raise ValueError("Use an order reference of 3 to 64 letters, digits or simple separators. Do not enter personal information.")
        # ON CONFLICT handles concurrent duplicate provider order claims without changing the existing row.
        linked=self.db.query(P+""" INSERT INTO venue_referrals(id,venue_id,expires_epoch,state,external_order,recorded_at)
            SELECT r.id,r.venue_id,r.expires_epoch,'operator_reported',p.j->>'order',statement_timestamp()
            FROM p JOIN venue_referrals r ON r.id=(p.j->>'id')::uuid
            WHERE r.state='issued' AND r.expires_epoch>=extract(epoch from statement_timestamp())
            ON CONFLICT (id) DO UPDATE SET state='operator_reported',external_order=excluded.external_order,
                recorded_at=excluded.recorded_at
            WHERE venue_referrals.state='issued'
              AND venue_referrals.expires_epoch>=extract(epoch from statement_timestamp())
              AND NOT EXISTS (SELECT 1 FROM venue_referrals d WHERE d.venue_id=venue_referrals.venue_id
                 AND d.external_order=excluded.external_order)
            RETURNING replace(id::text,'-','');""",dict(id=ref,order=order))
        if not linked:
            raise ValueError("This referral or venue order was already recorded, or the code expired.")
        return ref

def index(service):
    rows=service.recent()
    items="".join(f'<li><a href="/referrals/{r["id"].replace("-","")}">{h(r["name"])}</a> · {h(r["created_at"][:10])} · {"Reported, not verified" if r["state"]!="issued" else "Code issued; no sale recorded"}</li>' for r in rows)
    return panel("LOCAL ATTRIBUTION","Referral ledger",
        '<p><a href="/discover">Discover venues</a>. A referral identifies the source, not a payment or completed booking.</p>'
        +(f"<ul>{items}</ul>" if items else "<p>No referrals yet. Start one from a verified venue card.</p>"))

def detail(service,ref,token):
    row=service.get(ref)
    if not row:
        return None
    status="Code issued; no sale recorded" if row["state"]=="issued" else "Operator reported · not independently verified"
    form=f"""<p>Locally signed code. No code has been sent to this venue.</p>
         <label>Referral code<input readonly value="{h(service.code(row))}"></label>
         <p>Valid for 90 days from issue. <a href="{h(row['website'])}">Open the venue website</a> (opens the untracked venue link).</p>"""
    if row["state"]=="issued" and row["active"]:
        form+=f"""<h3>Record an order reference</h3><p>Use a reference from a venue or ticket provider. Recording it here is a manual note, not proof of purchase.</p>
        <form action="/referrals/record" method="post">{token_input(token)}
        <input type="hidden" name="code" value="{h(service.code(row))}">
        <label>External order reference<input name="order" maxlength="64" required></label>
        <p><button>Record as unverified</button></p></form>"""
    elif row["external_order"]:
        form+=f'<p>Order reference: {h(row["external_order"])}. No commission has been credited.</p>'
    else:
        form+='<p>This referral code has expired.</p>'
    return '<p><a href="/referrals">Back to referral ledger</a></p>'+panel(status,row["name"],form)
