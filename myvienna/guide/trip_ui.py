"""Editorial itineraries and a read-only comparison of verified places."""
import re
from urllib.parse import urlencode

from myvienna.discovery.discovery import maps_search
from myvienna.web_helpers import h, panel
from myvienna.catalog.place_profiles import photo_markup, tags_markup

TRIPS = {
    "coffeehouses": ("Classic coffeehouses", "Two historic coffeehouses in central Vienna.",
                     "cafe-central", ("cafe-central","cafe-schwarzenberg")),
    "after-dark": ("Vienna after dark", "Jazz clubs and a Prater show venue. Check the official programmes before you go.",
                   "porgy-bess", ("porgy-bess","jazzland","mirage-prater")),
    "open-air": ("Vienna from above", "Two viewpoints in different districts. Pick one if you are short on time.",
                 "kahlenberg", ("gloriette","kahlenberg")),
    "group-dinner": ("Dinner with a group", "Three restaurants with information for groups. Ask the venue about dates and prices.",
                     "sperling-augarten", ("sperling-augarten","labstelle-vienna","seven-north-vienna")),
}

def compare_link(ids):
    return "/compare?"+urlencode({"places":",".join(ids)})

def collection_grid():
    cards=[]
    for key,(name,summary,cover,ids) in TRIPS.items():
        cards.append(f"""<article class="card place-card collection-card">
            {photo_markup(cover)}<div class="place-body"><h3><a href="/plan?style={key}">{h(name)}</a></h3>
            <p>{h(summary)}</p><a class="subtle-link" href="/plan?style={key}">Open collection</a></div></article>""")
    return '<div class="cards collection-grid">'+"".join(cards)+'</div>'

def plan(catalog,style):
    if not style:
        return '<section class="travel-head"><p class="label">THE VIENNA EDIT</p><h1>Make a day of it.</h1><p>Start with a curated collection of real places.</p></section>'+collection_grid()
    if style not in TRIPS:
        return None
    name,summary,_,ids=TRIPS[style]
    rows=catalog.venues("vienna-at","all")
    indexed={r["id"]:r for r in rows}
    stops=[]
    for id in ids:
        r=indexed.get(id)
        if not r:
            continue
        stops.append(f'''<li class="stop">
          <div class="stop-media">{photo_markup(id)}</div><div class="stop-detail">
          <p class="label">{h(r["area"])}</p><h2><a href="/places/{h(id)}">{h(r["name"])}</a></h2>
          {tags_markup(r["tags"])}<p>{h(r["description"])}</p>
          <div class="profile-actions"><a class="button-quiet" href="/places/{h(id)}">Place details</a>
          <a href="{h(maps_search(r["name"]+" Vienna"))}">See on Google Maps</a></div>
          </div></li>''')
    return f"""<section class="travel-head"><a href="/plan">All collections</a><p class="label">THE VIENNA EDIT</p>
        <h1>{h(name)}</h1><p>{h(summary)}</p><a class="button-quiet" href="{h(compare_link(ids))}">Compare these places</a>
        </section><ol class="stops">{"".join(stops)}</ol>
        <p class="fine">This is an editorial guide, not a timed itinerary or a booking. Check the official sites before you go.</p>"""

def chooser(rows,selected):
    opts=lambda chosen: '<option value="">Choose a place</option>'+"".join(
        f'<option value="{h(r["id"])}"{" selected" if r["id"]==chosen else ""}>{h(r["name"])}</option>' for r in rows)
    fields="".join(f'<label>Place {n}<select name="p{n}">{opts(selected[n-1] if len(selected)>=n else "")}</select></label>'
                   for n in range(1,4))
    return f'<form class="compare-picker" action="/compare" method="get">{fields}<button>Compare places</button></form>'

def compare(catalog,q):
    rows=catalog.venues("vienna-at","all")
    index={r["id"]:r for r in rows}
    raw=q.get("places","")
    given=raw.split(",") if raw else [q.get(k,"") for k in ("p1","p2","p3")]
    bad = len(given)>3 or any(id and (not re.fullmatch(r"[a-z0-9-]{1,80}",id) or id not in index) for id in given)
    selected=list(dict.fromkeys(id for id in given[:3] if id in index)) if not bad else []
    header='<section class="travel-head"><p class="label">SIDE BY SIDE</p><h1>Compare places</h1><p>See the neighbourhood, type of place and official links together.</p></section>'
    lead=panel("YOUR PICKS","Choose two or three places",chooser(rows,selected))
    if bad:
        return 400,header+lead+'<p role="alert">Choose up to three places from the Vienna directory.</p>'
    if len(selected)<2:
        return 200,header+lead+'<p><a href="/plan">Start with a collection</a> if you need ideas.</p>'
    cards=[]
    for id in selected:
        r=index[id]
        cards.append(f"""<article class="card place-card">{photo_markup(id)}<div class="place-body">
            <h2><a href="/places/{h(id)}">{h(r["name"])}</a></h2>
            <p class="card-area">{h(r["area"])}</p>{tags_markup(r["tags"])}<p>{h(r["description"])}</p>
            <div class="profile-actions"><a href="{h(r["url"])}">Official website</a>
            <a href="{h(maps_search(r["name"]+" Vienna"))}">See on Google Maps</a></div></div></article>""")
    more='<p class="fine">No verified live prices or availability. Check the venue directly.</p>'
    return 200,header+lead+'<div class="cards compare-grid">'+"".join(cards)+'</div>'+more
