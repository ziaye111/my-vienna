"""Smoke-test the packaged entry point and visitor workflow via HTTP."""
import os
import re
import subprocess
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import urlopen

port=8768
base=f"http://127.0.0.1:{port}"
def hit(path,params=None,status=200):
    try:
        with urlopen(base+path,data=urlencode(params).encode() if params else None,timeout=8) as r:
            assert r.status==status
            return r.read().decode()
    except HTTPError as exc:
        assert exc.code==status,(path,exc.code)
        return exc.read().decode()

process=subprocess.Popen([sys.executable,"app.py"],env=dict(os.environ,MYVIENNA_PORT=str(port),
    MYVIENNA_PLACES_KEY=""),stdout=subprocess.DEVNULL)
try:
    for _ in range(35):
        if process.poll() is not None:
            raise RuntimeError("Test server exited")
        try:
            home=hit("/")
            break
        except (URLError,TimeoutError):
            time.sleep(.2)
    else:
        raise RuntimeError("Test server unavailable")
    assert "Vienna, your way." in home and "Explore collections" in home
    token=re.search(r'name="token" value="([^"]+)',home)[1]
    result=hit("/discover/interpret",dict(token=token,market="vienna-at",phrase="Café Central"))
    assert "1 places found" in result and "Café Central" in result and "Café Schwarzenberg" not in result
    result=hit("/discover/interpret",dict(token=token,market="vienna-at",phrase="dinner in Neubau"))
    assert "1 places found" in result and "Seven North" in result and "Sperling im Augarten" not in result
    result=hit("/discover/interpret",dict(token=token,market="vienna-at",phrase="jazz in the 1st district"))
    assert "Jazzland" in result and "Porgy &amp; Bess" in result
    for key in ("coffeehouses","after-dark","open-air","group-dinner"):
        assert "Compare these places" in hit("/plan?style="+key)
    assert "Collection not found" in hit("/plan?style=missing", status=404)
    query=hit("/compare?p1=jazzland&p2=porgy-bess")
    assert "Jazzland" in query and "Porgy &amp; Bess" in query and "Official website" in query
    assert "Choose up to three" in hit("/compare?p1=missing",status=400)
    mirage=hit("/places/mirage-prater")
    assert "Prater 75, 1020 Wien" in mirage and "https://mirage.wien/en/events" in mirage
    assert "Official 360" in mirage and "My Vienna does not sell these tickets" in mirage
    assert "not a photo of MIRAGE" in mirage
    cafe=hit("/places/cafe-central?photo=2")
    assert re.search(r'<img src="/venue-photo/cafe-central-exterior.jpg" alt="Café Central exterior',cafe)
    assert 'aria-current="true" aria-label="Café Central exterior' in cafe
    assert "Clayton Tang" in cafe
    invalid=hit("/places/cafe-central?photo=8")
    assert '<img src="/venue-photo/cafe-central.jpg" alt=' in invalid
    result=hit("/discover/interpret",dict(token=token,market="vienna-at",phrase="Mirage Prater"))
    assert "MIRAGE" in result and "1 places found" in result
    assert "Shortlist" in hit("/shortlist")
    assert "Operator sign-in" in hit("/admin",status=401)
    print("PASS: packaged launcher, named and district searches, collections, comparison, shortlist and owner guard.")
finally:
    process.terminate();process.wait(timeout=10)
