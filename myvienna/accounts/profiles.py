"""Owner-scoped details and photo drafts; public discovery never reads these tables."""
from base64 import b64decode, b64encode
import re
import struct
from uuid import UUID
import zlib

from myvienna.infra.sql import P
from myvienna.web_helpers import h, panel, token_input

SCHEMA="""
CREATE TABLE IF NOT EXISTS business_profile_details (
 business uuid PRIMARY KEY REFERENCES business_submissions(id) ON DELETE CASCADE,
 address text NOT NULL CHECK(length(address)<=220),
 phone text NOT NULL CHECK(length(phone)<=45), hours text NOT NULL CHECK(length(hours)<=220)
);
CREATE TABLE IF NOT EXISTS business_profile_photos (
 business uuid REFERENCES business_submissions(id) ON DELETE CASCADE,
 slot integer NOT NULL CHECK(slot BETWEEN 1 AND 3),
 png bytea NOT NULL CHECK(octet_length(png)<=1800000),
 updated_at timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(business,slot)
);
"""
BUSINESS=re.compile(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}")
PHOTO_RE=re.compile(r"/account/business-photo/([a-f0-9-]{36})/([1-3])")
REVIEW_RE=re.compile(r"/pilot/business-photo/([a-f0-9-]{36})/([1-3])")
MAX_BODY=8+4*640*640

def png_bytes(raw):
    """Client sends only pixels. Never parse an uploaded archive or image on the server."""
    if len(raw)<8:
        raise ValueError("Photo data is missing.")
    w,hgt=struct.unpack_from(">II",raw)
    if not (1<=w<=640 and 1<=hgt<=640 and len(raw)==8+4*w*hgt):
        raise ValueError("Photo is too large or could not be read.")
    def chunk(tag, data):
        block=tag+data
        return struct.pack(">I",len(data))+block+struct.pack(">I",zlib.crc32(block))
    samples=memoryview(raw)[8:]
    scanlines=b"".join(b"\x00"+samples[i:i+4*w].tobytes() for i in range(0,len(samples),4*w))
    return (b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack(">IIBBBBB",w,hgt,8,6,0,0,0))+
            chunk(b"IDAT",zlib.compress(scanlines,3))+chunk(b"IEND",b""))

class Profiles:
    def __init__(self,market):
        self.market,self.db=market,market.store
        self.db.query("BEGIN;"+SCHEMA+"COMMIT;")

    def get(self,owner,id):
        if not BUSINESS.fullmatch(id):
            return None
        rows=self.market.rows("""SELECT b.id,b.name,b.state,COALESCE(d.address,'') AS address,
         COALESCE(d.phone,'') AS phone,COALESCE(d.hours,'') AS hours,
         (SELECT COALESCE(json_agg(ph.slot ORDER BY ph.slot),'[]'::json) FROM business_profile_photos ph
          WHERE ph.business=b.id) AS slots
         FROM business_submissions b LEFT JOIN business_profile_details d ON d.business=b.id
         CROSS JOIN p WHERE b.id=(p.j->>'id')::uuid AND b.owner=(p.j->>'owner')::uuid""",
         dict(owner=owner,id=id))
        return rows[0] if rows else None

    def save(self,owner,id,fields):
        if not BUSINESS.fullmatch(id):
            return False
        def value(key,length):
            v=" ".join(fields.get(key,"").split())
            if len(v)>length or any(ord(c)<32 for c in v):
                raise ValueError("One of the business details is too long.")
            return v
        return bool(self.db.query(P+""", owned AS (
         SELECT b.id FROM business_submissions b CROSS JOIN p
         WHERE b.id=(p.j->>'id')::uuid AND b.owner=(p.j->>'owner')::uuid AND b.state='draft'
         FOR UPDATE OF b
        ) INSERT INTO business_profile_details(business,address,phone,hours)
        SELECT owned.id,p.j->>'address',p.j->>'phone',p.j->>'hours' FROM owned CROSS JOIN p
        ON CONFLICT(business) DO UPDATE SET address=excluded.address,phone=excluded.phone,hours=excluded.hours
        RETURNING business;""",dict(id=id,owner=owner,address=value("address",220),phone=value("phone",45),hours=value("hours",220))))

    def upload(self,owner,id,slot,raw):
        if not BUSINESS.fullmatch(id) or slot not in ("1","2","3"):
            return False
        image=png_bytes(raw)
        return bool(self.db.query(P+""", owned AS (
         SELECT b.id FROM business_submissions b CROSS JOIN p
         WHERE b.id=(p.j->>'id')::uuid AND b.owner=(p.j->>'owner')::uuid AND b.state='draft'
         FOR UPDATE OF b
        ) INSERT INTO business_profile_photos(business,slot,png)
        SELECT owned.id,(p.j->>'slot')::int,decode(p.j->>'png','base64') FROM owned CROSS JOIN p
        ON CONFLICT(business,slot) DO UPDATE SET png=excluded.png,updated_at=now() RETURNING business;""",
        dict(id=id,owner=owner,slot=slot,png=b64encode(image).decode("ascii"))))

    def remove(self,owner,id,slot):
        if not BUSINESS.fullmatch(id) or slot not in ("1","2","3"):
            return False
        return bool(self.db.query(P+""", owned AS (
          SELECT b.id FROM business_submissions b CROSS JOIN p
          WHERE b.id=(p.j->>'id')::uuid AND b.owner=(p.j->>'owner')::uuid AND b.state='draft'
          FOR UPDATE OF b
        ) DELETE FROM business_profile_photos ph USING owned,p
        WHERE ph.business=owned.id AND ph.slot=(p.j->>'slot')::int RETURNING ph.business;""",
        dict(owner=owner,id=id,slot=slot)))

    def read(self,owner,id,slot,review=False):
        if not BUSINESS.fullmatch(id):
            return None
        scope="b.state='pending'" if review else "b.owner=(p.j->>'owner')::uuid"
        data=self.db.query(P+f"""SELECT encode(ph.png,'base64') FROM business_profile_photos ph
           JOIN business_submissions b ON b.id=ph.business CROSS JOIN p
           WHERE b.id=(p.j->>'id')::uuid AND ph.slot=(p.j->>'slot')::int AND {scope};""",
           dict(owner=owner,id=id,slot=slot))
        return b64decode(data) if data else None

def details_html(row):
    return "".join(f'<p><strong>{name}:</strong> {h(row[key])}</p>'
                    for key,name in (("address","Address"),("phone","Business phone"),("hours","Opening hours"))
                    if row.get(key))

def editor(row, token):
    id=h(row["id"])
    title=h(row["name"])
    view='<p><a href="/account">Back to your account</a></p>'
    if row["state"]!="draft":
        return panel("PRIVATE BUSINESS PROFILE",row["name"],view+'<p>This profile is submitted and locked for review.</p>'+
            details_html(row)+"".join(f'<img class="draft-photo" alt="Photo {slot}" src="/account/business-photo/{id}/{slot}">' for slot in row["slots"]))
    controls=[]
    for slot in (1,2,3):
        path=f"/account/business-photo/{id}/{slot}"
        picture=(f'<img class="draft-photo" alt="Photo {slot}" src="{path}">' if slot in row["slots"] else "")
        remove=(f'<form method="post" action="/account/remove-business-photo">{token_input(token)}'
                f'<input type="hidden" name="id" value="{id}"><input type="hidden" name="slot" value="{slot}">'
                '<button class="button-quiet">Remove photo</button></form>') if picture else ""
        controls.append(f'''<div class="card"><h3>Photo {slot}</h3>{picture}
        <form class="photo-upload" data-upload="{path}" data-token="{h(token)}">
        <label>Choose a JPEG, PNG or WebP<input type="file" accept="image/jpeg,image/png,image/webp" required></label>
        <label class="check"><input type="checkbox" required> I have permission to share this photo.</label>
        <button>Save photo</button><p class="fine" role="status"></p></form>{remove}</div>''')
    return panel("PRIVATE BUSINESS PROFILE",row["name"],view+f"""
      <p>Add details for your own business. Photos and information stay private until you submit them for local review. Nothing is published automatically.</p>
      <form method="post" action="/account/business-details">{token_input(token)}
      <input type="hidden" name="id" value="{id}">
      <div class="fields">
      <label>Address<input name="address" maxlength="220" value="{h(row['address'])}"></label>
      <label>Business phone<input type="tel" name="phone" maxlength="45" value="{h(row['phone'])}"></label>
      <label>Opening hours<input name="hours" maxlength="220" value="{h(row['hours'])}"></label>
      </div><button>Save details</button></form>
      <h3>Business photos</h3><p class="fine">Up to three photos. Choose only images you own or have permission to share. Photo metadata is removed.</p>
      <div class="cards">{"".join(controls)}</div><script src="/profile.js" defer></script>""")
