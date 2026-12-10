from http.cookiejar import CookieJar
from urllib.request import build_opener, HTTPCookieProcessor
from urllib.parse import urlencode
import re
from myvienna.discovery.discovery import normalize_places

web=build_opener(HTTPCookieProcessor(CookieJar()))
base="http://127.0.0.1:8765"
def get(path,params=None):
    with web.open(base+path,data=urlencode(params).encode() if params else None,timeout=8) as r:
        return r.read().decode()
token=re.search(r'name="token" value="([^"]+)',get("/discover"))[1]
cases=[
 ("de","Wien auf deine Art.","Wo finde ich einen Gastgarten?","Essen im Freien","Sperling"),
 ("it","Vienna a modo tuo.","Cerco un caffè storico","Vienna classica","Central"),
 ("fr","Vienne à votre façon.","Je cherche de la musique live","Musique live","Porgy"),
 ("es","Viena a tu manera.","Quiero un mirador","Miradores","Kahlenberg"),
 ("en","Vienna, your way.","I want a jazz club","Live Music","Jazzland"),
]
for lang,heading,phrase,cat,place in cases:
    html=get("/language",dict(token=token,lang=lang,next="/"))
    assert f'lang="{lang}"' in html and heading in html
    assert f'https://www.wien.info/{lang}/' in html
    result=get("/discover/interpret",dict(token=token,phrase=phrase,market="vienna-at"))
    assert cat in result and place in result and phrase not in result,(lang,cat,place)
assert "No clear match" in get("/discover/interpret",dict(token=token,phrase="something unusual"))
results=normalize_places({"places":[{"displayName":{"text":"QA no real rating"},"rating":4.3,
  "userRatingCount":25,"googleMapsLinks":{"reviewsUri":"https://www.google.com/maps/place/test"}}]})
assert results[0]["rating"]==4.3 and results[0]["count"]==25 and results[0]["reviews"].startswith("https://")
print("PASS: five localized homepages and preserved language selection, five natural-language directory results, no-guess fallback, Google rendering data contract (fixture only).")
