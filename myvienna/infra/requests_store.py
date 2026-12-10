"""Database access through the installed PostgreSQL 18 psql client."""
from base64 import b64encode
import json
import os
from pathlib import Path
import subprocess
from uuid import uuid4

STATUSES = ("Saved", "Quote received", "Demo confirmed", "Demo completed")
SCHEMA = """
CREATE TABLE IF NOT EXISTS demo_requests (
 ref text PRIMARY KEY, created_at timestamptz NOT NULL DEFAULT now(),
 occasion text NOT NULL, dinner_date date NOT NULL, guests integer NOT NULL CHECK(guests BETWEEN 8 AND 60),
 budget integer NOT NULL CHECK(budget > 0), budget_drinks boolean NOT NULL,
 venue text NOT NULL, venue_name text NOT NULL, quote_total integer NOT NULL CHECK(quote_total >= 0),
 deposit integer NOT NULL CHECK(deposit >= 0), includes_drink boolean NOT NULL,
 photography boolean NOT NULL, status text NOT NULL DEFAULT 'Saved'
 CHECK (status IN ('Saved','Quote received','Demo confirmed','Demo completed')),
 UNIQUE (occasion, dinner_date, guests, budget, budget_drinks, venue, photography)
);
"""
class RequestStore:
    def __init__(self):
        cfg = Path(os.environ["LOCALAPPDATA"]) / "MyViennaPg18" / "app-db.json"
        self.cfg = json.loads(cfg.read_text(encoding="utf-8-sig"))
        self.query(SCHEMA)

    def query(self, sql, payload=None):
        c = self.cfg
        command_input=sql.encode()
        if payload is not None:
            data=b64encode(json.dumps(payload).encode())
            # Pass values on stdin instead of exposing credentials or user data in command arguments.
            command_input=b"\\set payload '"+data+b"'\n"+command_input
        env = dict(os.environ, PGPASSWORD=c["password"], PGCLIENTENCODING="UTF8", PGCONNECT_TIMEOUT="4")
        result = subprocess.run([c["psql"], "-X", "-w", "-qAt", "-v", "ON_ERROR_STOP=1",
                                 "-h", c["host"], "-p", str(c["port"]), "-U", c["user"],
                                 "-d", c["dbname"]],
                                input=command_input, capture_output=True, env=env, timeout=12)
        if result.returncode:
            raise RuntimeError("The local PostgreSQL operation did not succeed.")
        return result.stdout.decode("utf-8").strip()

    def save(self, plan, venue, photo):
        payload = dict(ref="MV-" + uuid4().hex[:12].upper(), occasion=plan.occasion,
                       dinner_date=plan.date.isoformat(), guests=plan.guests, budget=plan.budget,
                       budget_drinks=plan.drinks, venue=venue["id"], venue_name=venue["name"],
                       quote_total=venue["total"], deposit=venue["deposit"],
                       includes_drink=venue["includes_drink"], photography=photo)
        return self.query("""
            INSERT INTO demo_requests (ref, occasion, dinner_date, guests, budget, budget_drinks,
                venue, venue_name, quote_total, deposit, includes_drink, photography)
            SELECT x.ref, x.occasion, x.dinner_date, x.guests, x.budget, x.budget_drinks, x.venue,
                x.venue_name, x.quote_total, x.deposit, x.includes_drink, x.photography
            FROM json_populate_record(null::demo_requests, convert_from(decode(:'payload','base64'),'UTF8')::json) x
            ON CONFLICT (occasion,dinner_date,guests,budget,budget_drinks,venue,photography)
            DO UPDATE SET venue=excluded.venue RETURNING ref;
        """, payload)

    def list(self):
        return json.loads(self.query("""
            SELECT COALESCE(json_agg(r),'[]'::json)
            FROM (SELECT * FROM demo_requests ORDER BY created_at DESC LIMIT 100) r;
        """))

    def advance(self, ref, expected):
        if expected not in STATUSES[:-1]:
            return False
        return bool(self.query("""
            WITH p AS (SELECT convert_from(decode(:'payload','base64'),'UTF8')::json AS j)
            UPDATE demo_requests AS r SET status=p.j->>'next' FROM p
            WHERE r.ref=p.j->>'ref' AND r.status=p.j->>'expected' RETURNING r.ref;
        """, dict(ref=ref, expected=expected, next=STATUSES[STATUSES.index(expected)+1])))
