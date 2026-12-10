"""HTML and server-side form validation for the local marketplace pilot."""
from datetime import date
from decimal import Decimal
from myvienna.web_helpers import h, options, panel, token_input, city_label, clean
import re
from uuid import UUID

REF = re.compile(r"FT-[0-9A-F]{12}")


def money(amount, market):
    digits = market["minor_digits"]
    major, minor = divmod(amount, 10**digits)
    value = f"{major:,}" + (f".{minor:0{digits}d}" if digits else "")
    return f"{market['currency']} {value}"





def home(db, token, owner=True):
    markets = db.markets()
    choices = options(markets, "id", lambda r: city_label(r) + " · " + r["currency"])
    rows = db.requests()
    inbox = "".join(f'<li><a href="/pilot/request/{r["ref"]}">{h(r["occasion"])}</a> · {h(city_label(r))} · {r["guests"]} guests · {r["quote_count"]} quote(s){" · Offer selected" if r["chosen"] else ""}</li>' for r in rows)
    return """<section class="hero"><p class="label">MY VIENNA / MARKETPLACE PILOT</p>
    <h1>Plan a group event.</h1><p>Find venues by city and compare quote totals, required charges and deposits before choosing.</p>
    <span class="pill">LOCAL OPERATOR PREVIEW</span></section>""" + panel("01 / INQUIRY", "Create a group request", f"""
    <p><a href="/demo">Try the fictional 16-person demo instead</a>.</p>
    <p>Use a budget in the selected city’s currency. Save here first; nothing is sent to a venue.</p>
    <form method="post" action="/pilot/new">{token_input(token)}<div class="fields">
    <label>City and currency<select name="market">{choices}</select></label>
    <label>Occasion<input name="occasion" maxlength="80" placeholder="Birthday dinner" required></label>
    <label>Event date<input name="event_date" type="date" min="{date.today()}" required></label>
    <label>Guests<input name="guests" type="number" min="2" max="2000" value="16" required></label>
    <label>Total group budget<input name="budget" inputmode="decimal" value="800" maxlength="15" required></label>
    </div><label class="check"><input name="covers_drinks" type="checkbox" value="1" checked> Budget should include drinks</label>
    <button>Save group request</button></form>""") + panel("02 / INBOX","Requests",f"""
    {'<p><a href="/pilot/setup">Manage cities and venues</a></p>' if owner else ""}
    {f'<ul class="pilot-list">{inbox}</ul>' if inbox else '<p>No pilot requests yet.</p>'}""")

def setup(db, token):
    choices = options(db.markets(), "id", city_label)
    venue_list = "".join(f'<li>{h(v["label"])} · {h(city_label(v))} · {v["capacity"]} guests</li>' for v in db.venues())
    return '<p><a href="/pilot">Back to pilot</a></p>' + panel("OPERATIONS", "Add a city", f"""
    <p>Vienna is already set up. You can add another city without changing code.</p>
    <form method="post" action="/pilot/market">{token_input(token)}<div class="fields">
    <label>City ID<input name="id" maxlength="40" placeholder="zurich-ch" required></label>
    <label>City name<input name="city" maxlength="80" required></label>
    <label>Country code<input name="country" maxlength="2" placeholder="CH" required></label>
    <label>Currency code<input name="currency" maxlength="3" placeholder="CHF" required></label>
    <label>Decimal places<select name="minor_digits"><option>0</option><option>1</option><option selected>2</option><option>3</option></select></label>
    <label>Time zone ID<input name="timezone" maxlength="80" placeholder="Europe/Zurich" required></label>
    </div><p>Use standard country, currency, and time-zone codes. No currency conversion is performed.</p><button>Save city</button></form>""") + panel("OPERATIONS","Add a partner venue",f"""
    <p>This creates a local venue record. It does not notify the business or publish a listing.</p>
    <form method="post" action="/pilot/venue">{token_input(token)}<div class="fields">
    <label>City<select name="market">{choices}</select></label>
    <label>Venue name<input name="label" maxlength="100" required></label>
    <label>District / neighbourhood<input name="district" maxlength="80" required></label>
    <label>Maximum guests<input name="capacity" type="number" min="2" max="2000" required></label>
    </div><p><button>Save venue</button></p></form>
    {f'<ul class="pilot-list">{venue_list}</ul>' if venue_list else '<p>No pilot venues yet.</p>'}""")

def details(db, ref, token, owner=True):
    r = db.request(ref)
    if not r:
        return None
    quotes = db.quotes(ref)
    eligible = [v for v in db.venues() if v["market"] == r["market"] and v["capacity"] >= r["guests"]
                and v["id"] not in {q["venue"] for q in quotes}]
    back = "/pilot" if owner else "/staff/bookings"
    out = f"""<p><a href="{back}">Back to bookings</a></p><section class="panel"><p class="label">{ref}</p>
    <h2>{h(r['occasion'])}</h2><p>{h(city_label(r))} · {h(r['event_date'])} · {r['guests']} guests ·
    {money(r['budget'],r)} budget{" including drinks" if r['covers_drinks'] else ""}</p>
    <p>{"An offer is selected locally. The venue has not received a booking." if r['chosen'] else "Open for quotes. This is not a reservation."}</p></section>"""
    if quotes:
        out += '<div class="cards">'
    for q in quotes:
        total = q["menu"] + q["charges"]
        budget = "Over budget" if total > r["budget"] else "Drinks not priced" if r["covers_drinks"] and q["drinks"] != "Included" else "Within budget"
        out += f"""<article class="card"><p class="pill">{budget}</p><h3>{h(q['label'])}</h3>
        <p>{h(q['district'])}</p><dl><dt>Quoted total</dt><dd>{money(total,r)}</dd>
        <dt>Drinks</dt><dd>{h(q['drinks'])}</dd><dt>Required charges</dt><dd>{money(q['charges'],r)} included</dd>
        <dt>Upfront</dt><dd>{money(q['deposit'],r)} credited to the total</dd>
        <dt>Availability</dt><dd>{h(q['availability'])}</dd></dl>"""
        if r["chosen"] == q["id"]:
            out += "<strong>Selected locally</strong>"
        elif owner and not r["chosen"] and q["availability"] == "Venue says available":
            out += f"""<form method="post" action="/pilot/select">{token_input(token)}
             <input type="hidden" name="ref" value="{ref}"><input type="hidden" name="quote" value="{q['id']}"><button>Select locally</button></form>"""
        out += "</article>"
    if quotes:
        out += "</div>"
    if not r["chosen"]:
        if not eligible:
            out += panel("QUOTES","Add a quote", '<p>No unquoted venue in this city can fit the group.</p>')
        else:
            choices = options(eligible, "id", lambda v: v["label"])
            out += panel("QUOTES","Record a venue quote", f"""
            <p>Enter the amount for the whole group in {h(r['currency'])}. Use “Venue says available” only after receiving confirmation of availability.</p>
            <form method="post" action="/pilot/quote">{token_input(token)}
            <input type="hidden" name="ref" value="{ref}">
            <div class="fields"><label>Venue<select name="venue">{choices}</select></label>
            <label>Menu subtotal<input name="menu" inputmode="decimal" required></label>
            <label>Mandatory charges<input name="charges" inputmode="decimal" value="0" required></label>
            <label>Deposit credited to total<input name="deposit" inputmode="decimal" value="0" required></label>
            <label>Drinks<select name="drinks"><option>Extra / unknown</option><option>Included</option></select></label>
            <label>Availability<select name="availability"><option>Awaiting reply</option><option>Venue says available</option></select></label>
            </div><p><button>Save quote</button></p></form>""")
    return out

def require(value, pattern, message):
    if not re.fullmatch(pattern, value):
        raise ValueError(message)
    return value


def count(data, key, low, high):
    value = int(require(data.get(key,""),r"[0-9]{1,4}",f"Enter a number for {key.replace('_',' ')}."))
    if not low <= value <= high:
        raise ValueError(f"Enter {key.replace('_',' ')} between {low} and {high}.")
    return value

def amount(data,key,market,allow_zero=True):
    digits = market["minor_digits"]
    decimal = rf"(?:[.,][0-9]{{1,{digits}}})?" if digits else ""
    raw = require(data.get(key,""),r"[0-9]{1,9}"+decimal,
                  f"Enter {key} as a valid {market['currency']} amount.")
    value = int(Decimal(raw.replace(",", ".")) * 10**digits)
    if not allow_zero and value <= 0:
        raise ValueError(f"{key.capitalize()} must be greater than zero.")
    return value

def submit(db,path,d):
    if path == "/pilot/market":
        key= require(d.get("id",""),r"[a-z0-9]+(?:-[a-z0-9]+)*","Use a city ID like vienna-at.")
        if len(key)>40:
            raise ValueError("City ID is too long.")
        if not db.add_market(dict(id=key,city=clean(d,"city",80),
            country=require(d.get("country","").upper(),r"[A-Z]{2}","Use a two-letter country code."),
            currency=require(d.get("currency","").upper(),r"[A-Z]{3}","Use a three-letter currency code."),
            minor_digits=count(d,"minor_digits",0,3),
            timezone=require(clean(d,"timezone",80),r"(?:[A-Za-z0-9_+-]+/)+[A-Za-z0-9_+-]+","Use a time zone such as Europe/Vienna."))):
            raise ValueError("This city or city ID is already in use.")
        return "/pilot/setup"
    if path in ("/pilot/venue","/pilot/new"):
        market = next((x for x in db.markets() if x["id"]==d.get("market")),None)
        if not market:
            raise ValueError("Choose a city.")
        if path == "/pilot/venue":
            if not db.add_venue(dict(market=market["id"],label=clean(d,"label",100),
                district=clean(d,"district",80),capacity=count(d,"capacity",2,2000))):
                raise ValueError("That venue name is already in use in this city.")
            return "/pilot/setup"
        day = date.fromisoformat(d.get("event_date",""))
        if day < date.today():
            raise ValueError("Choose today or a future date.")
        ref=db.add_request(dict(market=market["id"],event_date=day.isoformat(),occasion=clean(d,"occasion",80),
            guests=count(d,"guests",2,2000),budget=amount(d,"budget",market,False),covers_drinks=d.get("covers_drinks")=="1"))
        return "/pilot/request/"+ref
    if path not in ("/pilot/quote","/pilot/select"):
        return None
    ref = require(d.get("ref",""),REF,"Choose a request.")
    req = db.request(ref)
    if not req or req["chosen"]:
        raise ValueError("This request is not open for new offers.")
    if path == "/pilot/select":
        if not db.select_quote(ref,str(UUID(d.get("quote","")))):
            raise ValueError("That quote cannot be selected.")
    else:
        menu=amount(d,"menu",req,False)
        charges=amount(d,"charges",req)
        deposit=amount(d,"deposit",req)
        if deposit > menu+charges:
            raise ValueError("The deposit cannot exceed the quoted total.")
        drinks=d.get("drinks")
        availability=d.get("availability")
        if drinks not in ("Included","Extra / unknown") or availability not in ("Awaiting reply","Venue says available"):
            raise ValueError("Choose a drinks and availability option.")
        if not db.add_quote(dict(request_ref=ref,venue=str(UUID(d.get("venue",""))),menu=menu,
            charges=charges,deposit=deposit,drinks=drinks,availability=availability)):
            raise ValueError("That venue is not eligible or already has a quote.")
    return "/pilot/request/"+ref
