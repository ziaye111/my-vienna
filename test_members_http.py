import http.cookiejar
import os
import re
import secrets
import subprocess
import struct
import sys
import time
from urllib.error import HTTPError,URLError
from urllib.parse import urlencode
from urllib.request import build_opener,HTTPCookieProcessor,Request
from myvienna.infra.sql import P
from myvienna.infra.requests_store import RequestStore
from myvienna.accounts.operator_auth import config_path,set_password

base="http://127.0.0.1:8766"
tag=secrets.token_hex(8)
env=dict(os.environ,MYVIENNA_AUTH_TEST=tag,MYVIENNA_PORT="8766")
os.environ["MYVIENNA_AUTH_TEST"]=tag
path=config_path()
password=secrets.token_urlsafe(27)
set_password(password,path)
a,b,op=[build_opener(HTTPCookieProcessor(http.cookiejar.CookieJar())) for _ in range(3)]
anon=build_opener()
emails=["qa-"+tag+"-a@example.invalid","qa-"+tag+"-b@example.invalid"]
label="QA private listing "+tag

def hit(c,path,data=None,status=200):
    raw=urlencode(data).encode() if data is not None else None
    try:
        with c.open(base+path,data=raw,timeout=10) as r:
            assert r.status==status,(path,r.status)
            return r.read().decode()
    except HTTPError as exc:
        assert exc.code==status,(path,exc.code,exc.read().decode()[:250])
        return exc.read().decode()

def token(html):
    return re.search(r'name="token" value="([^"]+)',html)[1]

process = None
try:
    process=subprocess.Popen([sys.executable,"app.py"],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    for _ in range(30):
        if process.poll() is not None:
            raise RuntimeError("Test server exited")
        try: landing=hit(anon,"/account/register");break
        except (URLError,TimeoutError): time.sleep(.2)
    else: raise RuntimeError("Login page unavailable")
    t=token(landing)
    hit(anon,"/account/business",dict(token=t),401)
    for idx,client in enumerate((a,b)):
        if idx==1: time.sleep(3.2)
        home=hit(client,"/account/register",dict(token=t,email=emails[idx],password=password,confirm=password))
        assert "Your business listings" in home
    draft=hit(a,"/account/business",dict(token=t,market="vienna-at",name=label,kind="photographer",
        website="https://example.invalid/",about="Test photographer not for publication",tag_photography="1",tag_events="1"))
    id=re.search(r'name="id" value="([a-f0-9-]+)"',draft)[1]
    assert all(x in draft for x in (label,"Private draft","Photography","Private Events"))
    editor="/account/business-profile?id="+id
    assert "Business photos" in hit(a,editor)
    hit(b,editor,status=404)
    et=token(hit(a,editor))
    hit(a,"/account/business-details",dict(token=et,id=id,address="QA private address",phone="01 555 555",hours="Test hours"))
    assert "QA private address" in hit(a,editor)
    pth="/account/business-photo/"+id+"/1"
    def photo(client,path,body=None,form_token="",expect=200):
        headers={"X-Form-Token":form_token,"Content-Type":"application/octet-stream"} if body else {}
        try:
            with client.open(Request(base+path,data=body,headers=headers),timeout=10) as r:
                assert r.status==expect,(path,r.status)
                return r.read()
        except HTTPError as exc:
            assert exc.code==expect,(path,exc.code)
    pixels=struct.pack(">II",128,128)+secrets.token_bytes(128*128*4)
    photo(a,pth,pixels,expect=403)
    photo(a,pth,b"not pixels",form_token=et,expect=400)
    photo(a,pth,pixels,form_token=et)
    assert photo(a,pth).startswith(bytes.fromhex("89504e47"))
    photo(b,pth,expect=404)
    photo(anon,pth,expect=404)
    assert label not in hit(b,"/account")
    hit(b,"/account/submit-business",dict(token=t,id=id),404)
    assert label not in hit(anon,"/discover")
    queued=hit(a,"/account/submit-business",dict(token=t,id=id))
    assert "Awaiting local review" in queued
    hit(anon,"/pilot/business-review",status=401)
    hit(op,"/operator/login",dict(token=t,password=password))
    assert label in hit(op,"/pilot/business-review")
    assert "QA private address" in hit(op,"/pilot/business-review")
    review=pth.replace("/account/","/pilot/")
    assert photo(op,review).startswith(bytes.fromhex("89504e47"))
    photo(a,pth,pixels,form_token=et,expect=404)
    hit(a,"/account/logout",dict(token=t))
    assert label not in hit(a,"/account")
    logged=hit(a,"/account/login",dict(token=t,email=emails[0].upper(),password=password))
    assert label in logged
    assert label not in hit(anon,"/discover")
    print("PASS: registration, login, owner-only drafts, cross-account write rejected, private review, no public listing, logout and return.")
finally:
    if process:
        process.terminate();process.wait(timeout=10)
    path.unlink(missing_ok=True)
    RequestStore().query(P+""" DELETE FROM business_submissions b USING member_accounts a,p
        WHERE b.owner=a.id AND (a.email=p.j->>'a' OR a.email=p.j->>'b');""",dict(a=emails[0],b=emails[1]))
    RequestStore().query(P+""" DELETE FROM member_accounts a USING p
        WHERE a.email=p.j->>'a' OR a.email=p.j->>'b';""",dict(a=emails[0],b=emails[1]))
