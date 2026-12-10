"""Curated place profiles, cross-category tags, and licensed local photo metadata."""
from myvienna.paths import PROJECT_ROOT
import re
from myvienna.infra.sql import P
from myvienna.web_helpers import h, panel, token_input

ADD_VENUES = (
    dict(id="mirage-prater",category="events",name="MIRAGE – The Event Location in the Prater",
         area="Vienna, 2nd district",
         description="A mirror-tent venue in the Prater for dinner shows, live performances and private events.",
         url="https://mirage.wien/en"),
    dict(id="kahlenberg",category="views",name="Kahlenberg Viewpoint",area="Vienna, 19th district",
         description="A hilltop terrace with views across Vienna, the Danube and nearby vineyards.",
         url="https://www.wien.info/en/livable-vienna/parks-green-spaces/kahlenberg-337908"),
    dict(id="gloriette",category="views",name="Schönbrunn Gloriette",area="Vienna, 13th district",
         description="A hilltop pavilion in the palace gardens looking out over Schönbrunn and Vienna.",
         url="https://www.wien.info/en/art-culture/imperial-sights/gloriette-347148"),
    dict(id="cafe-central",category="classic",name="Café Central",area="Vienna, 1st district",
         description="Historic coffeehouse in Palais Ferstel with Viennese dishes and pastries.",
         url="https://cafecentral.wien/en/reservation/"),
    dict(id="cafe-schwarzenberg",category="classic",name="Café Schwarzenberg",area="Vienna, 1st district",
         description="A traditional Ringstraße coffeehouse that also hosts live music.",
         url="https://www.cafe-schwarzenberg.at/en/events/"),
    dict(id="porgy-bess",category="music",name="Porgy & Bess",area="Vienna, 1st district",
         description="Jazz and music club on Riemergasse. Check the venue for individual shows.",
         url="https://porgy.at/en/page/faq/"),
    dict(id="jazzland",category="music",name="Jazzland",area="Vienna, 1st district",
         description="Vienna jazz club near Schwedenplatz. The event programme is on its official site.",
         url="https://www.jazzland.at/e_home.php"),
)
TAGS = {"dining":"Group Dining","classic":"Classic Vienna","music":"Live Music","outdoor":"Outdoor Dining","views":"Scenic Views","events":"Private Events"}
VENUE_TAGS = {
    "mirage-prater":("events","music","dining"),
    "kahlenberg":("views",),"gloriette":("views",),
    "sperling-augarten":("dining","outdoor"),"labstelle-vienna":("dining",),"seven-north-vienna":("dining",),
    "cafe-central":("classic",),"cafe-schwarzenberg":("classic","music"),
    "porgy-bess":("music",),"jazzland":("music",),
}
# File, visible caption, author, licence name, licence URL, original file-page URL.
PHOTOS = {
    "mirage-prater":("prater-near-mirage.jpg","Prater Ferris wheel nearby; not a photo of MIRAGE","Anna Saini","CC BY-SA 4.0","https://creativecommons.org/licenses/by-sa/4.0/","https://commons.wikimedia.org/wiki/File:Riesenrad_Prater_Wien.jpg"),
    "kahlenberg":("kahlenberg.jpg","Vienna seen from Kahlenberg","Nico Kaiser","CC BY 2.0","https://creativecommons.org/licenses/by/2.0/","https://commons.wikimedia.org/wiki/File:Wien,_vom_Kahlenberg.jpg"),
    "gloriette":("gloriette.jpg","Schönbrunn Gloriette, south side","C. Stadler/Bwag","CC BY-SA 4.0","https://creativecommons.org/licenses/by-sa/4.0/","https://commons.wikimedia.org/wiki/File:Wien_-_Sch%C3%B6nbrunn,_Gloriette.JPG"),
    "sperling-augarten":("augarten.jpg","Augarten entrance nearby; not the restaurant interior","C. Stadler/Bwag","CC BY-SA 4.0","https://creativecommons.org/licenses/by-sa/4.0/","https://commons.wikimedia.org/wiki/File:Wien_-_Augarten,_Eingangsportal.JPG"),
    "cafe-central":("cafe-central.jpg","Café Central interior, archival photo (2004)","Andreas Praefcke","CC BY 3.0","https://creativecommons.org/licenses/by/3.0/","https://commons.wikimedia.org/wiki/File:Wien_Cafe_Central_2004.jpg"),
    "cafe-schwarzenberg":("cafe-schwarzenberg.jpg","Inside Café Schwarzenberg (2015)","Andreas Faessler","CC BY-SA 4.0","https://creativecommons.org/licenses/by-sa/4.0/","https://commons.wikimedia.org/wiki/File:Cafe_schwarzenberg.jpg"),
    "porgy-bess":("porgy-bess.jpg","Porgy & Bess exterior, archival photo (2008)","Manfred Werner / Tsui","CC BY-SA 3.0","https://creativecommons.org/licenses/by-sa/3.0/","https://commons.wikimedia.org/wiki/File:Porgy%26Bess_Vienna_2008.jpg"),
    "jazzland":("jazzland.jpg","Jazzland exterior, archival photo","Gugerell","CC0 1.0","https://creativecommons.org/publicdomain/zero/1.0/","https://commons.wikimedia.org/wiki/File:Wien_01_Jazzland_a_02.jpg"),
}
PHOTO_DIR=PROJECT_ROOT/"venue-photos"
EXTRA_PHOTOS = {
    "cafe-central":(
        ("cafe-central-exterior.jpg","Café Central exterior (2013)","Clayton Tang","CC BY-SA 3.0","https://creativecommons.org/licenses/by-sa/3.0/","https://commons.wikimedia.org/wiki/File:Cafe_Central_in_Vienna_exterior.JPG"),
    ),
    "kahlenberg":(
        ("kahlenberg-terrace.jpg","Kahlenberg viewing terrace (2021)","Otto Domes","CC BY-SA 4.0","https://creativecommons.org/licenses/by-sa/4.0/","https://commons.wikimedia.org/wiki/File:Kahlenberg-Aussichtsterrasse.jpg"),
    ),
}
FILES={p[0] for p in PHOTOS.values()} | {p[0] for photos in EXTRA_PHOTOS.values() for p in photos}
SLUG=re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
SCHEMA = """
CREATE TABLE IF NOT EXISTS verified_venue_tags (
 venue_id text NOT NULL REFERENCES verified_venue_catalog(id), tag text NOT NULL
 CHECK(tag IN ('dining','classic','music','outdoor','views','events')), PRIMARY KEY(venue_id,tag)
);
DO $$ BEGIN
 IF EXISTS (SELECT 1 FROM pg_constraint WHERE conname='verified_venue_tags_tag_check'
     AND conrelid='verified_venue_tags'::regclass
     AND pg_get_constraintdef(oid) NOT LIKE '%events%') THEN
   ALTER TABLE verified_venue_tags DROP CONSTRAINT verified_venue_tags_tag_check;
   ALTER TABLE verified_venue_tags ADD CONSTRAINT verified_venue_tags_tag_check
     CHECK(tag IN ('dining','classic','music','outdoor','views','events'));
 END IF;
END $$;
CREATE INDEX IF NOT EXISTS verified_venue_tags_category ON verified_venue_tags(tag,venue_id);
"""
def seed_tags(db):
    db.query(SCHEMA)
    mapping=[{"id":k,"tag":tag} for k, tags in VENUE_TAGS.items() for tag in tags]
    db.query(P+""" INSERT INTO verified_venue_tags(venue_id,tag)
      SELECT r.id,r.tag FROM p CROSS JOIN
      json_to_recordset(convert_from(decode(:'payload','base64'),'UTF8')::json) AS r(id text,tag text)
      ON CONFLICT DO NOTHING;""",mapping)

def tags_markup(tags):
    return '<div class="place-tags">' + "".join(f'<span class="place-tag">{h(TAGS[t])}</span>' for t in tags if t in TAGS) + "</div>"

def photo_markup(id, detail=False, asset=None):
    p=asset or PHOTOS.get(id)
    if not p or not (PHOTO_DIR/p[0]).is_file():
        return "" if detail else '<div class="place-no-photo"><span>VIENNA</span><small>No verified photo</small></div>'
    f,caption,credit,license,license_url,source=p
    return f"""<figure class="place-photo {'place-photo-large' if detail else ''}">
      <img src="/venue-photo/{h(f)}" alt="{h(caption)}" decoding="async" {'loading="lazy"' if not detail else ''}>
      <figcaption>{h(caption)} · <a href="{h(source)}">{h(credit)}</a> · <a href="{h(license_url)}">{h(license)}</a></figcaption></figure>"""

def photo_gallery(id, selected):
    photos=[p for p in (PHOTOS.get(id), *EXTRA_PHOTOS.get(id,())) if p and (PHOTO_DIR/p[0]).is_file()]
    if not photos:
        return ""
    if len(photos)==1:
        return photo_markup(id,detail=True,asset=photos[0])
    active=int(selected)-1 if selected and re.fullmatch(r"[1-9]",selected) else 0
    active=active if active<len(photos) else 0
    buttons=[]
    for index, asset in enumerate(photos):
        current=' aria-current="true"' if index==active else ''
        number=index+1
        buttons.append(f'<a href="/places/{h(id)}?photo={number}#venue-photos"{current} aria-label="{h(asset[1])}">'
                       f'<img src="/venue-photo/{h(asset[0])}" alt="" loading="lazy"><span>{number}</span></a>')
    ordinals=f'<p class="fine">{active+1} / {len(photos)}</p>'
    return ('<section class="venue-gallery" id="venue-photos"><h3>Venue photos</h3>'+
            photo_markup(id,detail=True,asset=photos[active])+ordinals+
            '<div class="gallery-tabs" aria-label="Choose a photo">'+"".join(buttons)+'</div></section>')

def page(r, token, referral_token=None, photo=None):
    from myvienna.discovery.discovery import maps_search
    referral = "" if r["category"]=="views" or not referral_token else f'''<form method="post" action="/referrals/issue">{token_input(referral_token)}
    <input type="hidden" name="venue" value="{h(r["id"])}"><button>Create referral code</button></form>'''
    info=""
    if r["id"]=="mirage-prater":
        info="""<div class="venue-quick"><p class="label">PRATER · LEOPOLDSTADT</p>
        <p><strong>Prater 75, 1020 Wien</strong></p>
        <p>Tickets, schedules and rental inquiries are handled by MIRAGE. My Vienna does not sell these tickets.</p>
        <div class="profile-actions">
        <a class="button-primary" href="https://mirage.wien/en/events">Official events and tickets</a>
        <a class="button-quiet" href="https://mirage.wien/en/eventlocation-mirage">Venue rental</a>
        <a class="button-quiet" href="https://www.mirage.wien/en/virtueller-rundgang">Official 360° tour</a>
        </div></div>"""
    return """<p><a href="/discover">Back to Discover</a></p>"""+panel("VERIFIED VENUE PROFILE",r["name"],f"""
    {tags_markup(r["tags"])}
    {photo_gallery(r["id"],photo)}
    {info}
    <p>{h(r["area"])}</p><p>{h(r["description"])}</p>
    <p>Check dates, capacity, availability and prices with the venue. This is not a partner listing or a booking confirmation.</p>
    <div class="profile-actions"><a href="{h(r["url"])}">Official website</a>
    <a href="{h(maps_search(r["name"]+" Vienna"))}">See on Google Maps</a></div>
    <div class="profile-actions">{referral}
    <form method="post" action="/discover/check-site">{token_input(token)}
    <input type="hidden" name="venue" value="{h(r["id"])}"><button>Check venue website live</button></form></div>""")
