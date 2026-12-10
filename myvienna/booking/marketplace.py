"""Local pilot: markets, partner venues, requests and comparable quotes."""
from uuid import uuid4
from myvienna.infra.sql import P

SCHEMA = """
CREATE TABLE IF NOT EXISTS pilot_markets (
 id text PRIMARY KEY, city text NOT NULL, country text NOT NULL, currency text NOT NULL,
 minor_digits smallint NOT NULL CHECK (minor_digits BETWEEN 0 AND 3), timezone text NOT NULL,
 UNIQUE (city,country)
);
INSERT INTO pilot_markets VALUES ('vienna-at','Vienna','AT','EUR',2,'Europe/Vienna')
ON CONFLICT DO NOTHING;
CREATE TABLE IF NOT EXISTS pilot_venues (
 id uuid PRIMARY KEY, market text NOT NULL REFERENCES pilot_markets(id),
 label text NOT NULL, district text NOT NULL, capacity integer NOT NULL CHECK(capacity BETWEEN 2 AND 2000),
 UNIQUE (market,label), UNIQUE (id,market)
);
CREATE TABLE IF NOT EXISTS pilot_requests (
 ref text PRIMARY KEY, created_at timestamptz NOT NULL DEFAULT now(),
 market text NOT NULL REFERENCES pilot_markets(id), event_date date NOT NULL,
 occasion text NOT NULL, guests integer NOT NULL CHECK(guests BETWEEN 2 AND 2000),
 budget bigint NOT NULL CHECK(budget > 0), covers_drinks boolean NOT NULL,
 chosen uuid, UNIQUE (ref,market)
);
CREATE TABLE IF NOT EXISTS pilot_quotes (
 id uuid PRIMARY KEY, request_ref text NOT NULL, market text NOT NULL, venue uuid NOT NULL,
 created_at timestamptz NOT NULL DEFAULT now(),
 menu bigint NOT NULL CHECK(menu > 0), charges bigint NOT NULL CHECK(charges >= 0),
 deposit bigint NOT NULL CHECK(deposit >= 0 AND deposit <= menu+charges),
 drinks text NOT NULL CHECK(drinks IN ('Included','Extra / unknown')),
 availability text NOT NULL CHECK(availability IN ('Awaiting reply','Venue says available')),
 FOREIGN KEY (request_ref,market) REFERENCES pilot_requests(ref,market),
 FOREIGN KEY (venue,market) REFERENCES pilot_venues(id,market),
 UNIQUE (id,request_ref), UNIQUE (request_ref,venue)
);
DO $$ BEGIN
 IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname='pilot_chosen_quote_fk'
     AND conrelid='pilot_requests'::regclass) THEN
    ALTER TABLE pilot_requests ADD CONSTRAINT pilot_chosen_quote_fk
      FOREIGN KEY (chosen,ref) REFERENCES pilot_quotes(id,request_ref);
 END IF;
END $$;
CREATE INDEX IF NOT EXISTS pilot_requests_market_date_idx ON pilot_requests (market,event_date);
"""


class Marketplace:
    def __init__(self, store):
        self.store = store
        self.store.query("BEGIN;" + SCHEMA + "COMMIT;")

    def rows(self, sql, payload=None):
        import json
        select = "SELECT COALESCE(json_agg(r),'[]'::json) FROM (" + sql + ") r;"
        return json.loads(self.store.query((P if payload is not None else "") + select, payload))

    def markets(self):
        return self.rows("SELECT * FROM pilot_markets ORDER BY city,country")

    def venues(self):
        return self.rows("""SELECT v.*,m.city,m.country FROM pilot_venues v
                          JOIN pilot_markets m ON m.id=v.market ORDER BY m.city,v.label LIMIT 500""")

    def requests(self):
        return self.rows("""SELECT r.*,m.city,m.country,m.currency,m.minor_digits,m.timezone,
            (SELECT count(*) FROM pilot_quotes q WHERE q.request_ref=r.ref) AS quote_count
            FROM pilot_requests r JOIN pilot_markets m ON m.id=r.market
            ORDER BY r.created_at DESC LIMIT 100""")

    def request(self, ref):
        rows = self.rows("""SELECT r.*,m.city,m.country,m.currency,m.minor_digits,m.timezone
            FROM pilot_requests r JOIN pilot_markets m ON m.id=r.market CROSS JOIN p
            WHERE r.ref=p.j->>'ref'""", {"ref":ref})
        return rows[0] if rows else None

    def quotes(self, ref):
        return self.rows("""SELECT q.*,v.label, v.district FROM pilot_quotes q
            JOIN pilot_venues v ON v.id=q.venue CROSS JOIN p
            WHERE q.request_ref=p.j->>'ref' ORDER BY q.menu+q.charges,q.created_at""", {"ref":ref})

    def add_market(self, data):
        return self.store.query(P + """INSERT INTO pilot_markets
            SELECT p.j->>'id',p.j->>'city',p.j->>'country',p.j->>'currency',
                   (p.j->>'minor_digits')::smallint,p.j->>'timezone' FROM p
            ON CONFLICT DO NOTHING RETURNING id;""", data)

    def add_venue(self, data):
        return self.store.query(P + """INSERT INTO pilot_venues
            SELECT (p.j->>'id')::uuid,m.id,p.j->>'label',p.j->>'district',(p.j->>'capacity')::int
            FROM p JOIN pilot_markets m ON m.id=p.j->>'market'
            ON CONFLICT DO NOTHING RETURNING id;""", dict(data,id=str(uuid4())))

    def add_request(self, data):
        return self.store.query(P + """INSERT INTO pilot_requests
            (ref,market,event_date,occasion,guests,budget,covers_drinks)
            SELECT p.j->>'ref',m.id,(p.j->>'event_date')::date,p.j->>'occasion',
                   (p.j->>'guests')::int,(p.j->>'budget')::bigint,(p.j->>'covers_drinks')::boolean
            FROM p JOIN pilot_markets m ON m.id=p.j->>'market' RETURNING ref;""",
            dict(data,ref="FT-" + uuid4().hex[:12].upper()))

    def add_quote(self, data):
        return self.store.query(P + """INSERT INTO pilot_quotes
            (id,request_ref,market,venue,menu,charges,deposit,drinks,availability)
            SELECT (p.j->>'id')::uuid,r.ref,r.market,v.id,(p.j->>'menu')::bigint,
                   (p.j->>'charges')::bigint,(p.j->>'deposit')::bigint,p.j->>'drinks',p.j->>'availability'
            FROM p JOIN pilot_requests r ON r.ref=p.j->>'request_ref'
            JOIN pilot_venues v ON v.id=(p.j->>'venue')::uuid AND v.market=r.market AND v.capacity>=r.guests
            WHERE r.chosen IS NULL
            ON CONFLICT DO NOTHING RETURNING id;""", dict(data,id=str(uuid4())))

    def select_quote(self, ref, quote):
        return self.store.query(P + """UPDATE pilot_requests AS r SET chosen=q.id
            FROM p JOIN pilot_quotes q ON q.id=(p.j->>'quote')::uuid
            WHERE r.ref=p.j->>'ref' AND q.request_ref=r.ref AND r.chosen IS NULL
              AND q.availability='Venue says available'
            RETURNING r.ref;""", dict(ref=ref,quote=quote))
