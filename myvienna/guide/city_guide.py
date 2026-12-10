"""Customer-facing home page and durable local shortlist."""
from myvienna.infra.sql import P
from myvienna.web import locale_ui
from myvienna.web_helpers import h, panel, token_input
from myvienna.catalog.place_profiles import SLUG, photo_markup, tags_markup
from myvienna.guide import trip_ui

SCHEMA="""
CREATE TABLE IF NOT EXISTS saved_vienna_places (
 venue_id text PRIMARY KEY REFERENCES verified_venue_catalog(id),
 saved_at timestamptz NOT NULL DEFAULT now()
);
"""
class Guide:
    def __init__(self,catalog):
        self.catalog=catalog
        self.db=catalog.db
        self.db.query(SCHEMA)

    def toggle(self,id,action):
        if not SLUG.fullmatch(id) or len(id)>80 or action not in ("save","remove"):
            raise ValueError("Choose a place and an action.")
        if action=="save":
            self.db.query(P+""" INSERT INTO saved_vienna_places(venue_id)
                SELECT v.id FROM p JOIN verified_venue_catalog v ON v.id=p.j->>'id'
                ON CONFLICT DO NOTHING;""",{"id":id})
        else:
            self.db.query(P+""" DELETE FROM saved_vienna_places s USING p WHERE s.venue_id=p.j->>'id';""",{"id":id})

    def saved(self):
        return self.catalog.market.rows("""SELECT v.id,v.name,v.area,v.description,v.category,
            (SELECT COALESCE(json_agg(t.tag ORDER BY t.tag),'[]'::json) FROM verified_venue_tags t WHERE t.venue_id=v.id) AS tags
            FROM saved_vienna_places s JOIN verified_venue_catalog v ON v.id=s.venue_id
            ORDER BY s.saved_at DESC LIMIT 100""")

    def contains(self,id):
        return self.db.query(P+"""SELECT EXISTS(
            SELECT 1 FROM saved_vienna_places s CROSS JOIN p WHERE s.venue_id=p.j->>'id'
        );""",{"id":id})=="t"

def save_button(id,token,saved=False,next_page="profile"):
    return f"""<form method="post" class="save-form" action="/shortlist/update">{token_input(token)}
      <input type="hidden" name="id" value="{h(id)}">
      <input type="hidden" name="return_to" value="{h(next_page)}">
      <button class="button-quiet" name="action" value="{'remove' if saved else 'save'}">{'Remove from shortlist' if saved else 'Save place'}</button></form>"""

def card(r, token=None, is_saved=False):
    return f"""<article class="card place-card">{photo_markup(r["id"])}
      <div class="place-body">{tags_markup(r["tags"])}
      <h3><a href="/places/{h(r['id'])}">{h(r['name'])}</a></h3>
      <p class="card-area">{h(r['area'])}</p><p>{h(r['description'])}</p>
      {save_button(r['id'],token,is_saved,'shortlist') if token and is_saved else ''}</div></article>"""

def category_button(token,id,title,desc):
    return f"""<form method="post" action="/discover/search">{token_input(token)}
      <input type="hidden" name="market" value="vienna-at"><input type="hidden" name="source" value="directory">
      <button class="guide-category" name="category" value="{id}">
      <strong>{h(title)}</strong><span>{h(desc)}</span></button></form>"""

def home(guide,token):
    choices=(
      ("classic","Classic Vienna","Coffeehouses and familiar favourites"),
      ("music","Live Music","Jazz clubs and coffeehouse music"),
      ("views","Scenic Views","Look out over Vienna"),
      ("dining","Group Dining","Places to start planning dinner"),
    )
    feature=[]
    for id in ("mirage-prater","kahlenberg"):
        r=guide.catalog.profile(id)
        if r:
            feature.append(card(r))
    photo=photo_markup("kahlenberg",detail=True)
    total=len(guide.catalog.venues("vienna-at","all"))
    return f"""<section class="guide-hero"><div class="guide-intro">
      <p class="label">A LOCAL GUIDE TO VIENNA</p><h1>Vienna, your way.</h1>
      <p>Find a classic café, a night of jazz or a view worth the walk. Save the places you’d like to visit.</p>
      <form class="hero-search" method="post" action="/discover/interpret">{token_input(token)}
      <input type="hidden" name="market" value="vienna-at">
      <label for="hero-phrase">Describe what you want to find</label>
      <div><input id="hero-phrase" name="phrase" maxlength="160" placeholder="{h(locale_ui.tr("Try a phrase"))}" required>
      <button>Explore places</button></div></form>
      <div class="profile-actions"><a href="/discover">Browse the directory</a> <a href="/plan">Explore collections</a></div>
      <p class="guide-count">{total} verified places to explore</p></div><div class="guide-hero-media">{photo}</div></section>
      {panel("PICK A MOOD","What are you in the mood for?",'<div class="guide-categories">'+"".join(category_button(token,*choice) for choice in choices)+'</div>')}
      {panel("THE VIENNA EDIT","Explore collections",trip_ui.collection_grid())}
      {panel("START HERE","Featured places",'<div class="cards">'+"".join(feature)+'</div>')}
      {locale_ui.guide_link()}
      {panel("FOR GROUPS","Planning a dinner together?",'<p><a href="/demo">Try comparing group quotes</a>. <a href="/account/register">Register your business</a>.</p>')}"""

def shortlist(guide,token):
    rows=guide.saved()
    return panel("YOUR VIENNA","My shortlist",
                 '<p>This shortlist is shared by browsers using this local installation.</p>'+
                 ('<p><a class="button-primary" href="'+h(trip_ui.compare_link([r["id"] for r in rows[:3]]))+'">Compare recent saved places</a></p>' if rows else '')+
                 ('<div class="cards">'+"".join(card(r,token,True) for r in rows)+'</div>' if rows else
                  '<p>No saved places yet. <a href="/discover">Explore places</a> and save one from its profile.</p>'))
