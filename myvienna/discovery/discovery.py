"""Private search history, a small verified directory, and optional live Places results."""
import json
import os
import re
import threading
import time
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from urllib.request import build_opener, HTTPRedirectHandler, HTTPSHandler, Request
from myvienna.infra.network_tls import local_tls
from urllib.error import URLError
from uuid import UUID, uuid4

from myvienna.infra.sql import P
from myvienna.catalog import place_profiles
from myvienna.web import locale_ui
from myvienna.web_helpers import h, options, panel, token_input, city_label

SCHEMA = """
CREATE TABLE IF NOT EXISTS venue_search_history (
 id uuid PRIMARY KEY, created_at timestamptz NOT NULL DEFAULT now(),
 market text NOT NULL REFERENCES pilot_markets(id),
 category text NOT NULL CHECK(category IN ('all','dining','classic','music','outdoor','events','photo','views')),
 source text NOT NULL CHECK(source IN ('directory','google')),
 outcome text NOT NULL CHECK(outcome IN ('started','results','empty','unavailable'))
);
DO $$ BEGIN
 IF EXISTS (SELECT 1 FROM pg_constraint WHERE conname='venue_search_history_category_check'
     AND conrelid='venue_search_history'::regclass
     AND pg_get_constraintdef(oid) NOT LIKE '%views%') THEN
   ALTER TABLE venue_search_history DROP CONSTRAINT venue_search_history_category_check;
   ALTER TABLE venue_search_history ADD CONSTRAINT venue_search_history_category_check
     CHECK(category IN ('all','dining','classic','music','outdoor','events','photo','views'));
 END IF;
END $$;
CREATE INDEX IF NOT EXISTS venue_search_history_recent ON venue_search_history (created_at DESC,id);
"""
CATEGORIES = {
    "views": ("Scenic Views", "scenic viewpoints and observation decks", "tourist_attraction"),
    "all": ("All places", "restaurants and venues", None),
    "classic": ("Classic Vienna", "historic Viennese coffee houses", "cafe"),
    "music": ("Live Music", "live music and jazz clubs", None),
    "outdoor": ("Outdoor Dining", "restaurants with gardens and outdoor seating", "restaurant"),
    "dining": ("Group dining", "group dining restaurants", "restaurant"),
    "events": ("Private event venues", "private event venues", "event_venue"),
    "photo": ("Photographers", "event photographers", None)
}
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None

class GooglePlaces:
    def __init__(self):
        raw = os.environ.get("MYVIENNA_PLACES_KEY", "").strip()
        self.key = raw if re.fullmatch(r"[A-Za-z0-9_-]{20,200}",raw) else ""
        self.lock=threading.Lock()
        self.last=0.0
        self.window=0.0
        self.used=0

    def search(self,market,category):
        if not self.key:
            return None
        with self.lock:
            now=time.monotonic()
            if now-self.window>86400:
                self.window,self.used=now,0
            if (self.used and now-self.last<2) or self.used>=25:
                return None
            self.last=now
            self.used+=1
        _, words, kind = CATEGORIES[category]
        payload=dict(textQuery=f"{words} in {market['city']}, {market['country']}",
                     regionCode=market["country"],languageCode=locale_ui.LOCALE.get(),pageSize=10,
                     rankPreference="RELEVANCE")
        if kind:
            payload["includedType"]=kind
        req=Request("https://places.googleapis.com/v1/places:searchText",
                    data=json.dumps(payload).encode(),
                    headers={"Content-Type":"application/json","X-Goog-Api-Key":self.key,
                             "X-Goog-FieldMask":"places.displayName,places.formattedAddress,places.rating,places.userRatingCount,places.googleMapsUri,places.googleMapsLinks.reviewsUri,places.attributions"},
                    method="POST")
        try:
            with build_opener(HTTPSHandler(context=local_tls()),NoRedirect()).open(req,timeout=5) as res:
                raw=res.read(200001)
            if len(raw)>200000:
                return None
            return normalize_places(json.loads(raw))
        except (URLError, OSError, ValueError, TypeError):
            return None

def maps_search(name):
    return "https://www.google.com/maps/search/?"+urlencode({"api":1,"query":name})

def safe_link(raw, google=False):
    if not isinstance(raw,str) or len(raw)>2048 or any(ord(c)<32 for c in raw):
        return ""
    try:
        p=urlsplit(raw)
        allowed={"maps.google.com","www.google.com","maps.app.goo.gl","goo.gl"}
        return raw if p.scheme=="https" and p.hostname and not p.username and not p.password and not p.port and (not google or p.hostname in allowed) else ""
    except ValueError:
        return ""

def normalize_places(payload):
    if not isinstance(payload,dict) or not isinstance(payload.get("places",[]),list):
        raise ValueError("Invalid Places response")
    out=[]
    for p in payload.get("places",[])[:10]:
        if not isinstance(p,dict): continue
        d=p.get("displayName")
        name=d.get("text") if isinstance(d,dict) else None
        if not isinstance(name,str) or not name.strip(): continue
        rating=p.get("rating")
        count=p.get("userRatingCount")
        addr=p.get("formattedAddress")
        attr=p.get("attributions")
        providers = []
        if isinstance(attr,list):
            for item in attr[:20]:
                if isinstance(item,dict) and isinstance(item.get("provider"),str):
                    providers.append((item["provider"][:160],safe_link(item.get("providerUri"))))
        links = p.get("googleMapsLinks")
        reviews = safe_link(links.get("reviewsUri"),google=True) if isinstance(links,dict) else ""
        out.append(dict(reviews=reviews,name=name[:200],area=addr[:220] if isinstance(addr,str) else "",
                        rating=rating if type(rating) in (float,int) and 0<=rating<=5 else None,
                        count=count if type(count) is int and count>=0 else 0,
                        maps=safe_link(p.get("googleMapsUri"),google=True) or maps_search(name),
                        providers=providers))
    return sorted(out,key=lambda r:(r["rating"] if r["rating"] is not None else -1,r["count"]),reverse=True)

class Discovery:
    def __init__(self,market,catalog):
        self.catalog=catalog
        self.market=market
        self.db=market.store
        self.db.query(SCHEMA)
        self.google=GooglePlaces()

    def history(self,limit=30,before=None,one=None):
        where=""
        payload={"limit":limit}
        if one:
            where=" WHERE s.id=(p.j->>'id')::uuid "
            payload["id"]=str(UUID(one))
        elif before:
            where=""" WHERE (s.created_at,s.id) < (SELECT created_at,id FROM venue_search_history WHERE id=(p.j->>'id')::uuid) """
            payload["id"]=str(UUID(before))
        return self.market.rows("""SELECT s.*,m.city,m.country FROM venue_search_history s
                JOIN pilot_markets m ON m.id=s.market CROSS JOIN p """+where+
                " ORDER BY s.created_at DESC,s.id DESC LIMIT (SELECT (j->>'limit')::int FROM p)",payload)

    def perform(self,data,focus=None,district=None):
        market=next((m for m in self.market.markets() if m["id"]==data.get("market")),None)
        category,source=data.get("category"),data.get("source")
        if not market or category not in CATEGORIES or source not in ("directory","google"):
            raise ValueError("Choose a city, category and search source.")
        event=str(uuid4())
        self.db.query(P+""" INSERT INTO venue_search_history(id,market,category,source,outcome)
            SELECT (j->>'id')::uuid,j->>'market',j->>'category',j->>'source','started' FROM p;
        """,dict(id=event,market=market["id"],category=category,source=source))
        if source=="google":
            results=self.google.search(market,category)
        else:
            results=[dict(r,maps=maps_search(r["name"]+" "+market["city"]))
                     for r in self.catalog.venues(market["id"],category)]
        if results is not None and source=="directory":
            if focus:
                results=[r for r in results if r["id"] in focus]
            if district is not None:
                results=[r for r in results if re.search(rf"\b{district}(?:st|nd|rd|th) district\b",r["area"])]
        outcome="unavailable" if results is None else "results" if results else "empty"
        self.db.query(P+""" UPDATE venue_search_history s SET outcome=j->>'outcome' FROM p
            WHERE s.id=(j->>'id')::uuid;""",dict(id=event,outcome=outcome))
        return dict(market=market,category=category,source=source,results=results,outcome=outcome)

def page(db,token,data=None,result=None,referral_token=None,intent=None):
    data=data or {}
    markets=options(db.market.markets(),"id",city_label)
    selected=data.get("market","vienna-at")
    markets=markets.replace(f'value="{h(selected)}"',f'value="{h(selected)}" selected',1)
    cats="".join(f'<option value="{k}" {"selected" if k==data.get("category","all") else ""}>{v[0]}</option>' for k,v in CATEGORIES.items())
    chosen=data.get("source","google" if db.google.key else "directory")
    source="Live Google ratings are configured." if db.google.key else "Live Google ratings need a Places API key. The verified Vienna directory is available now."
    history='<a href="/discover/history">Search history</a>' if referral_token else ""
    hint=("<p role='status' class='match-hint'>"+h(intent)+"</p>") if intent else ""
    form=f"""<section class="discover-hero"><p class="label">MY VIENNA / DISCOVER</p><h1>Find a real venue.</h1>
    <p>Search by mood, neighbourhood or a place you know.</p>
    <form class="hero-search" method="post" action="/discover/interpret">{token_input(token)}
    <input type="hidden" name="market" value="{h(selected)}">
    <label for="discover-phrase">Describe what you want to find</label>
    <div><input id="discover-phrase" name="phrase" maxlength="160" placeholder="{h(locale_ui.tr("Try a phrase"))}" required>
    <button>Search venues</button></div></form>{hint}</section>
    <details class="filter-box"><summary>Filters and Google ratings</summary>
      <p>{source} {history}</p>
      <form method="post" action="/discover/search">{token_input(token)}<div class="fields">
      <label>City<select name="market">{markets}</select></label>
      <label>Category<select name="category">{cats}</select></label>
      <label>Source<select name="source"><option value="directory" {"selected" if chosen=="directory" else ""}>Verified venue directory</option>
      <option value="google" {"selected" if chosen=="google" else ""}>Live Google Places</option></select></label></div>
      <p class="fine">Searches save city, category, source, time and outcome locally. Live searches send the city and category to Google.</p>
      <button>Search venues</button></form></details>"""
    active=data.get("category","all")
    chips=[]
    for category in ("all","classic","music","views","outdoor","dining"):
        label=CATEGORIES[category][0]
        pressed="true" if category==active else "false"
        chips.append(f'''<form method="post" action="/discover/search">{token_input(token)}
          <input type="hidden" name="market" value="{h(selected)}"><input type="hidden" name="source" value="{h(chosen)}">
          <button type="submit" class="chip" aria-pressed="{pressed}" name="category" value="{category}">{label}</button></form>''')
    form+=panel("EXPLORE BY CATEGORY","Find your kind of place",
                '<nav class="category-tray" aria-label="Venue categories">'+"".join(chips)+'</nav>')
    if result is None:
        featured=db.catalog.venues("vienna-at","classic") + db.catalog.venues("vienna-at","music")
        seen=set()
        cards=[]
        for r in featured:
            if r["id"] in seen: continue
            seen.add(r["id"])
            cards.append(f'''<article class="card place-card">{place_profiles.photo_markup(r["id"])}
                <div class="place-body">{place_profiles.tags_markup(r["tags"])}
                <h3><a href="/places/{h(r["id"])}">{h(r["name"])}</a></h3>
                <p>{h(r["area"])}</p><p>{h(r["description"])}</p></div></article>''')
        return form+panel("VIENNA / FEATURED","Places to start with",'<div class="cards">'+"".join(cards)+'</div>')
    rows=result["results"]
    if result["outcome"]=="unavailable":
        return form+panel("SEARCH SAVED","Live ratings unavailable","<p>Google Places is not configured, temporarily unavailable, or at the local request limit. No rating was invented. Try the verified venue directory.</p>")
    out=""
    if result["source"]=="google":
        out+='<p><span class="pill" translate="no">Google Maps</span> Results returned by Google Places, sorted here by rating, then rating count. <a href="https://support.google.com/contributionpolicy/answer/7400114">Google review policy</a>.</p>'
    else:
        out+="<p>Verified from venue websites. No Google ranking or live availability is shown.</p>"
    if not rows:
        out+="<p>No results for this configuration.</p>"
    out+='<div class="cards">'
    for r in rows:
        if result["source"]=="directory":
            out+=f'<article class="card place-card">{place_profiles.photo_markup(r["id"])}<div class="place-body">{place_profiles.tags_markup(r["tags"])}<h3><a href="/places/{h(r["id"])}">{h(r["name"])}</a></h3><p>{h(r["area"])}</p>'
        else:
            out+=f'<article class="card"><h3>{h(r["name"])}</h3><p>{h(r["area"])}</p>'
        if result["source"]=="google":
            out+=f'<p>Google Maps rating: {r["rating"]:.1f} / 5 · {r["count"]} ratings</p>' if r["rating"] is not None else '<p>No Google Maps rating reported.</p>'
            if r.get("reviews"):
                out+=f'<p><a href="{h(r["reviews"])}">Read reviews on Google Maps</a></p>'
            for label,link in r["providers"]:
                out+=f'<p>Source: <a href="{h(link)}">{h(label)}</a></p>' if link else f'<p>Source: {h(label)}</p>'
        else:
            out+=f'<p>{h(r["description"])}</p><p><a href="{h(r["url"])}">Venue website</a></p>'
            if r["category"]!="views" and referral_token:
                out+=f'''<form method="post" action="/referrals/issue">{token_input(referral_token)}
                  <input type="hidden" name="venue" value="{h(r["id"])}"><button>Create referral code</button></form>'''
            out+=f'''<form class="check" method="post" action="/discover/check-site">{token_input(token)}
              <input type="hidden" name="venue" value="{h(r["id"])}"><button>Check venue website live</button></form>'''
        out+=f'<p><a href="{h(r["maps"])}">See on Google Maps</a></p>'
        out+=("</div>" if result["source"]=="directory" else "")+"</article>"
    return form+panel("SEARCH SAVED","Real places",f'<p class="result-count">{len(rows)} places found</p>'+out+"</div>")

def history_page(db,before=None):
    rows=db.history(before=before)
    items="".join(f'<li>{h(r["created_at"][:16].replace("T"," "))} · {h(city_label(r))} · {h(CATEGORIES[r["category"]][0])} · {h(r["source"])} · {h(r["outcome"])} · <a href="/discover?reuse={h(r["id"])}">Load this search</a></li>' for r in rows)
    more=f'<p><a href="/discover/history?before={h(rows[-1]["id"])}">Older searches</a></p>' if len(rows)==30 else ""
    return panel("POSTGRESQL / LOCAL ONLY","Search history",f'<p><a href="/discover">New search</a>. Loading a search fills its filters; it doesn’t call Google until you press Search.</p>{f"<ul>{items}</ul>" if items else "<p>No searches saved yet.</p>"}{more}')
