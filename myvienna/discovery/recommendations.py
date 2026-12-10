"""Opt-in first-party recommendations. No Google place content enters this model."""
from collections import defaultdict
from datetime import date
import threading

from myvienna.infra.sql import P
from myvienna.discovery.discovery import CATEGORIES, maps_search
from myvienna.web_helpers import h, panel, token_input
from myvienna.catalog.place_profiles import photo_markup, tags_markup

SCHEMA = """
CREATE TABLE IF NOT EXISTS discovery_preferences (
 owner uuid PRIMARY KEY REFERENCES member_accounts(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS discovery_interests (
 owner uuid NOT NULL REFERENCES discovery_preferences(owner) ON DELETE CASCADE,
 market text NOT NULL REFERENCES pilot_markets(id),
 tag text NOT NULL CHECK(tag IN ('classic','music','outdoor','dining','events','photo','views')),
 day date NOT NULL DEFAULT current_date,
 PRIMARY KEY(owner,market,tag,day)
);
"""
LABELS = {tag:item[0] for tag,item in CATEGORIES.items() if tag != "all"}

def tags(place):
    return ({place["category"]} | set(place["tags"])) & LABELS.keys()

def rank(places, interests, limit=6):
    scores = defaultdict(float)
    today = date.today()
    for entry in interests:
        age = max(0,(today-date.fromisoformat(entry["day"])).days)
        if age < 30:
            scores[entry["tag"]] += 0.5**(age/7)
    candidates = []
    for place in places:
        matched = sorted(tags(place) & scores.keys(), key=lambda tag:(-scores[tag],tag))
        if not matched:
            continue
        score = scores[matched[0]] + 0.35*sum(scores[t] for t in matched[1:])
        candidates.append((score,place,matched[0]))
    candidates.sort(key=lambda c:(-c[0],c[1]["name"].casefold(),c[1]["id"]))
    # The first cards cover distinct strongest interests when the catalog allows it.
    first, rest, shown = [], [], set()
    for _,place,reason in candidates:
        target = rest if reason in shown else first
        target.append((place,reason))
        shown.add(reason)
    return (first+rest)[:limit]

def related(places, current, limit=3):
    keytags=tags(current)
    scored=[]
    for p in places:
        common=keytags & tags(p)
        if common and p["id"]!=current["id"]:
            similarity=len(common)/len(keytags | tags(p))
            scored.append((similarity,p,sorted(common)[0]))
    return [(p,tag) for _,p,tag in sorted(scored,key=lambda c:(-c[0],c[1]["name"].casefold(),c[1]["id"]))[:limit]]

class Recommendations:
    def __init__(self, market, catalog):
        self.market,self.catalog=market,catalog
        self.db=market.store
        self.lock=threading.Lock()
        self.db.query("BEGIN;"+SCHEMA+"DELETE FROM discovery_interests WHERE day<=current_date-30;COMMIT;")

    def enabled(self,owner):
        return bool(self.market.rows("""SELECT 1 FROM discovery_preferences d CROSS JOIN p
           WHERE d.owner=(p.j->>'owner')::uuid""",{"owner":owner}))

    def configure(self,owner,choice):
        with self.lock:
            data={"owner":owner}
            if choice=="enable":
                self.db.query(P+"""INSERT INTO discovery_preferences(owner)
                    SELECT (p.j->>'owner')::uuid FROM p ON CONFLICT DO NOTHING;""",data)
            elif choice=="disable":
                self.db.query(P+"""DELETE FROM discovery_preferences d USING p
                    WHERE d.owner=(p.j->>'owner')::uuid;""",data)
            elif choice=="clear":
                self.db.query(P+"""DELETE FROM discovery_interests d USING p
                    WHERE d.owner=(p.j->>'owner')::uuid;""",data)
            else:
                raise ValueError("Invalid personalization setting.")

    def observe(self,owner,market,tag):
        if tag not in LABELS:
            return
        with self.lock:
            self.db.query("DELETE FROM discovery_interests WHERE day<=current_date-30;")
            self.db.query(P+"""INSERT INTO discovery_interests(owner,market,tag)
                SELECT d.owner,p.j->>'market',p.j->>'tag' FROM discovery_preferences d CROSS JOIN p
                WHERE d.owner=(p.j->>'owner')::uuid ON CONFLICT DO NOTHING;""",
                dict(owner=owner,market=market,tag=tag))

    def results(self,owner,market):
        rows=self.market.rows("""SELECT i.tag,i.day FROM discovery_interests i CROSS JOIN p
           WHERE i.owner=(p.j->>'owner')::uuid AND i.market=p.j->>'market' AND i.day>current_date-30""",
           dict(owner=owner,market=market))
        return rank(self.catalog.venues(market,"all"),rows)

def cards(rows, why):
    return '<div class="cards">'+"".join(
        f'<article class="card place-card">{photo_markup(p["id"])}<div class="place-body">'
        f'{tags_markup(p["tags"])}<h3><a href="/places/{h(p["id"])}">{h(p["name"])}</a></h3>'
        f'<p>{h(p["area"])}</p><p>{h(why.format(LABELS[tag]))}</p></div></article>' for p,tag in rows
    )+'</div>'

def page(service,member,token,city):
    if not member:
        return panel("FOR YOU","Make Vienna yours",
            '<p><a href="/account/login">Sign in</a> to opt in to recommendations based on the categories you explore. '
            '<a href="/discover">Browse without an account</a>.</p>')
    valid={m["id"]:m["city"] for m in service.market.markets()}
    city=city if city in valid else "vienna-at"
    links=" ".join(f'<a href="/for-you?city={h(k)}">{h(v)}</a>' for k,v in valid.items())
    enabled=service.enabled(member["id"])
    results=service.results(member["id"],city) if enabled else []
    toggle=(' <button name="choice" value="clear">Clear recommendation history</button>'
            ' <button name="choice" value="disable">Turn off and clear</button>') if enabled else (
            '<button name="choice" value="enable">Turn on personalization</button>')
    expl='<p>Your recommendations use up to 30 days of categories you searched while signed in. '
    expl+='They do not use Google ratings, precise location, or other people’s activity.</p>'
    state=('<p>Personalization is off.</p>' if not enabled else '<p>Personalization is on.</p>')
    nextstep= '<p><a href="/discover">Explore a category</a> to start getting suggestions here.</p>'
    return panel("FOR YOU","Suggestions in "+valid[city],expl+state+f"<p>{links}</p>"+
        f'<form method="post" action="/for-you/settings">{token_input(token)}{toggle}</form>'+
        (cards(results,"Because you searched {}.") if results else nextstep))
