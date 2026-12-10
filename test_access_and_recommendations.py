"""HTTP verification for staff access and separate first-party interests."""
import http.cookiejar
import os
import re
import secrets
import subprocess
import sys
import time
from datetime import date,timedelta
from urllib.error import HTTPError,URLError
from urllib.parse import urlencode
from urllib.request import build_opener,HTTPCookieProcessor
from myvienna.infra.sql import P
from myvienna.infra.requests_store import RequestStore
from myvienna.accounts.operator_auth import config_path,set_password

port=8767
base=f"http://127.0.0.1:{port}"
tag=secrets.token_hex(8)
env=dict(os.environ,MYVIENNA_AUTH_TEST=tag,MYVIENNA_PORT=str(port),MYVIENNA_PLACES_KEY="")
os.environ["MYVIENNA_AUTH_TEST"]=tag
path=config_path()
password=secrets.token_urlsafe(27)
set_password(password,path)
a,b,op,anon=[build_opener(HTTPCookieProcessor(http.cookiejar.CookieJar())) for _ in range(4)]
emails=["access-"+tag+"-a@example.invalid","access-"+tag+"-b@example.invalid"]
occasion="QA access "+tag

def hit(c,path,data=None,status=200):
    raw=urlencode(data).encode() if data is not None else None
    try:
        with c.open(base+path,data=raw,timeout=12) as res:
            assert res.status==status,(path,res.status)
            return res.read().decode()
    except HTTPError as exc:
        body=exc.read().decode()
        assert exc.code==status,(path,exc.code,body[:420])
        return body

def token(html):
    return re.search(r'name="token" value="([^"]+)',html)[1]

process = None
try:
    process=subprocess.Popen([sys.executable,"app.py"],env=env,stdout=subprocess.DEVNULL)
    for _ in range(40):
        if process.poll() is not None:
            raise RuntimeError("Test server exited")
        try: landing=hit(anon,"/account/register");break
        except (URLError,TimeoutError): time.sleep(.25)
    else: raise RuntimeError("Test server unavailable")
    t=token(landing)
    hit(anon,"/admin",status=401)
    for idx,client in enumerate((a,b)):
        if idx==1: time.sleep(3.2)
        hit(client,"/account/register",dict(token=t,email=emails[idx],password=password,confirm=password))
    hit(a,"/pilot/business-review",status=403)
    hit(op,"/operator/login",dict(token=t,password=password))
    owner_token=token(hit(op,"/admin"))
    hit(op,"/admin/invite",dict(token=t,email=emails[0],role="bookings"),403)
    def invite(email,role):
        html=hit(op,"/admin/invite",dict(token=owner_token,email=email,role=role))
        return re.search(r'<code>([A-Za-z0-9_-]{43})</code>',html)[1]
    code=invite(emails[0],"bookings")
    assert code not in hit(op,"/admin")
    hit(b,"/staff/accept",dict(token=token(hit(b,"/staff")),code=code),400)
    old=token(hit(a,"/staff"))
    assert "Booking coordinator" in hit(a,"/staff/accept",dict(token=old,code=code))
    hit(a,"/staff/accept",dict(token=old,code=code),403)
    html=hit(a,"/staff/bookings")
    staff_token=token(html)
    assert 'Manage cities and venues' not in html
    assert "Record a venue quote" not in html
    request=hit(a,"/pilot/new",dict(token=staff_token,market="vienna-at",occasion=occasion,
        event_date=str(date.today()+timedelta(days=12)),guests="12",budget="720"))
    assert occasion in request
    for target in ("/admin","/pilot","/pilot/setup","/pilot/business-review","/referrals","/discover/history","/discover?reuse=x"):
        hit(a,target,status=403)
    for target in ("/admin/invite","/pilot/select","/pilot/market","/referrals/issue"):
        hit(a,target,dict(token=staff_token),403)
    code=invite(emails[1],"intake")
    assert "Business intake reviewer" in hit(b,"/staff/accept",dict(token=token(hit(b,"/staff")),code=code))
    hit(b,"/pilot/business-review")
    hit(b,"/staff/bookings",status=403)
    team=hit(op,"/admin")
    match=re.search(re.escape(emails[0])+r'[^<]+<form method="post" action="/admin/revoke">.*?name="id" value="([a-f0-9-]+)"',team,re.S)
    assert match
    hit(op,"/admin/revoke",dict(token=owner_token,id=match[1]))
    hit(a,"/staff/bookings",status=403)
    assert "revoke" in hit(op,"/admin")
    assert "Personalization is off" in hit(a,"/for-you")
    f=token(hit(a,"/for-you"))
    hit(a,"/for-you/settings",dict(token=f,choice="enable"))
    for _ in range(2):
        hit(a,"/discover/search",dict(token=t,market="vienna-at",category="music",source="directory"))
    html=hit(a,"/for-you")
    assert "Because you searched Live Music" in html and "Porgy" in html
    assert "Because you searched" not in hit(b,"/for-you")
    assert "Similar places" in hit(anon,"/places/jazzland")
    google=hit(anon,"/discover/search",dict(token=t,market="vienna-at",category="classic",source="google"))
    assert "Live ratings unavailable" in google
    assert "Because you searched" not in hit(a,"/for-you/settings",dict(token=f,choice="clear"))
    assert "Personalization is off" in hit(a,"/for-you/settings",dict(token=f,choice="disable"))
    print("PASS: owner-only changes, separate staff logins and roles, denial across routes, session-bound forms, revocation, opt-in and separate recommendations, related places, honest Google fallback.")
finally:
    if process:
        process.terminate();process.wait(timeout=10)
    path.unlink(missing_ok=True)
    db=RequestStore()
    for table in ("staff_access_events","staff_invites","staff_grants"):
        db.query(P+f"""DELETE FROM {table} t USING member_accounts a,p
           WHERE t.account=a.id AND (a.email=p.j->>'a' OR a.email=p.j->>'b');""",dict(a=emails[0],b=emails[1]))
    db.query(P+"""DELETE FROM member_accounts a USING p WHERE a.email=p.j->>'a' OR a.email=p.j->>'b';""",
             dict(a=emails[0],b=emails[1]))
    db.query(P+"""DELETE FROM pilot_requests r USING p WHERE r.occasion=p.j->>'occasion';""",dict(occasion=occasion))
