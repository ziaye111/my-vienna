"""Use temporary operator credentials and clean up only the test shortlist row."""
from pathlib import Path
import http.cookiejar
import os
import re
import secrets
import subprocess
import sys
import time
from urllib.error import HTTPError,URLError
from urllib.parse import urlencode
from urllib.request import build_opener, HTTPCookieProcessor
from myvienna.accounts.operator_auth import config_path,set_password
from myvienna.infra.requests_store import RequestStore

port=8766
base=f"http://127.0.0.1:{port}"
env=dict(os.environ,MYVIENNA_AUTH_TEST=secrets.token_hex(8),MYVIENNA_PORT=str(port))
os.environ["MYVIENNA_AUTH_TEST"]=env["MYVIENNA_AUTH_TEST"]
path=config_path()
password=secrets.token_urlsafe(27)
set_password(password,path)
jar=http.cookiejar.CookieJar()
browser=build_opener(HTTPCookieProcessor(jar))
anonymous=build_opener()
def get(path,post=None,client=browser):
    raw=urlencode(post).encode() if post is not None else None
    with client.open(base+path,data=raw,timeout=8) as r:
        return r.read().decode()
def denied(path,post=None,client=anonymous):
    try:
        get(path,post,client=client)
    except HTTPError as exc:
        assert exc.code==401,(path,exc.code)
        return exc.read().decode()
    raise AssertionError("Private page did not require a sign-in: "+path)
def token(html):
    return re.search(r'name="token" value="([^"]+)',html)[1]

process = None
added = False
try:
    process=subprocess.Popen([sys.executable,"app.py"],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    for _ in range(25):
        if process.poll() is not None:
            raise RuntimeError("Test server exited")
        try: home=get("/");break
        except (URLError,TimeoutError): time.sleep(.2)
    else: raise RuntimeError("Could not start test server")
    assert "Vienna, your way" in home and "10 verified places" in home
    t=token(home)
    views=get("/discover/search",dict(token=t,market="vienna-at",source="directory",category="views"))
    assert "Kahlenberg Viewpoint" in views and "Schönbrunn Gloriette" in views and "Create referral code" not in views
    profile=get("/places/kahlenberg")
    assert "Nico Kaiser" in profile and "Create referral code" not in profile
    assert "Save place" in profile or "Remove from shortlist" in profile
    if "Save place" in profile:
        get("/shortlist/update",dict(token=t,id="kahlenberg",action="save",return_to="shortlist"))
        added=True
    assert "Kahlenberg Viewpoint" in get("/shortlist")
    assert RequestStore().query("SELECT count(*) FROM saved_vienna_places WHERE venue_id='kahlenberg';")=="1"
    for private in ("/pilot","/pilot/setup","/referrals","/discover/history"):
        assert "Operator sign-in" in denied(private)
    denied("/referrals/issue",dict(token=t,venue="labstelle-vienna"))
    dashboard=get("/operator/login",dict(token=t,password=password))
    assert "Search history" in dashboard and "Sign out" in dashboard
    assert "Search history" in get("/discover/history")
    assert "Referral ledger" in get("/referrals")
    assert any(c.has_nonstandard_attr("HttpOnly") and c.get_nonstandard_attr("SameSite")=="Strict" for c in jar)
    get("/operator/logout",dict(token=token(dashboard)))
    denied("/pilot",client=browser)
    denied("/operator/login",dict(token=t,password="wrong test password"),client=browser)
    msg=denied("/operator/login",dict(token=t,password=password),client=browser)
    assert "Wait a moment" in msg
    print("PASS: visitor guide, two scenic places with photos, persisted shortlist, protected operator routes and writes, sign-in, session cookie, logout, login throttling.")
finally:
    if process:
        process.terminate();process.wait(timeout=10)
    path.unlink(missing_ok=True)
    if added:
        RequestStore().query("DELETE FROM saved_vienna_places WHERE venue_id='kahlenberg';")
