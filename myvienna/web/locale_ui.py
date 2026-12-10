"""Localized visitor presentation. Selection changes language, never audience profiling."""
from contextvars import ContextVar
from html import escape, unescape
from html.parser import HTMLParser
from http.cookies import SimpleCookie, CookieError
from myvienna.paths import PROJECT_ROOT
import re

LANGS={"en":"English","de":"Deutsch","it":"Italiano","fr":"Français","es":"Español"}
LOCALE=ContextVar("locale",default="en")
ROUTE=ContextVar("locale_route",default="/")
TABLE={}
for line in (PROJECT_ROOT/"locale.txt").read_text(encoding="utf-8-sig").splitlines():
    if line.strip():
        src,*variants=line.split("|")
        TABLE[src]=dict(zip(("de","it","fr","es"),variants,strict=True))
DYNAMIC=[(re.compile(re.escape(k).replace(r"\{\}",r"(.+?)")), k)
         for k in TABLE if "{}" in k]

def tr(s,lang=None):
    lang=lang or LOCALE.get()
    if lang=="en": return s
    if s in TABLE: return TABLE[s].get(lang,s)
    for pattern,key in DYNAMIC:
        m=pattern.fullmatch(s)
        if m:
            return TABLE[key][lang].format(tr(m[1],lang))
    return s

def safe_return(path):
    if path in ("/","/discover","/plan","/compare","/shortlist","/for-you","/account","/account/register","/account/login","/staff","/pilot","/admin"):
        return path
    if re.fullmatch(r"/places/[a-z0-9-]{1,80}",path):
        return path
    return "/"

def select_locale(raw,accept,path):
    chosen=None
    if raw and len(raw)<=8192:
        try:
            jar=SimpleCookie(); jar.load(raw)
            if "mv_language" in jar: chosen=jar["mv_language"].value
        except CookieError:
            pass
    if chosen not in LANGS:
        # Respect browser preference order, with English as the final fallback.
        proposed=[]
        for item in (accept or "")[:512].split(","):
            tag,_,weight=item.strip().partition(";")
            try:
                q=float(weight.strip().removeprefix("q=")) if weight else 1.0
            except ValueError:
                continue
            tag=tag.casefold().split("-",1)[0]
            if tag in LANGS and 0<q<=1:
                proposed.append((q,tag))
        chosen=max(proposed,key=lambda row:row[0])[1] if proposed else "en"
    LOCALE.set(chosen)
    ROUTE.set(safe_return("/discover" if path.startswith("/discover/") else
                          "/for-you" if path.startswith("/for-you/") else path))

def selector(token):
    lang=LOCALE.get()
    options="".join(f'<option value="{code}" lang="{code}"{" selected" if code==lang else ""}>{name}</option>'
                    for code,name in LANGS.items())
    return f"""<form class="language-switch" method="post" action="/language">
    <input type="hidden" value="{token}" name="token"><input type="hidden" name="next" value="{ROUTE.get()}">
    <label>Language<select name="lang">{options}</select></label><button>Apply</button></form>"""

def guide_link():
    lang=LOCALE.get()
    return f'<p><a href="https://www.wien.info/{lang}/" hreflang="{lang}">Official Vienna guide in your language</a></p>'

class TranslateText(HTMLParser):
    def __init__(self,lang):
        super().__init__(convert_charrefs=False)
        self.lang,self.output=lang,[]
        self.blocked=[]
    def handle_decl(self,d): self.output.append("<!"+d+">")
    def handle_starttag(self,tag,attrs):
        self.output.append(self.get_starttag_text())
        if tag in ("code","script","style","textarea") or dict(attrs).get("translate")=="no":
            self.blocked.append(tag)
    def handle_endtag(self,tag):
        if self.blocked and tag==self.blocked[-1]: self.blocked.pop()
        self.output.append("</"+tag+">")
    def handle_startendtag(self,tag,attrs): self.output.append(self.get_starttag_text())
    def handle_comment(self,d): self.output.append("<!--"+d+"-->")
    def handle_entityref(self,name): self.output.append("&"+name+";")
    def handle_charref(self,name): self.output.append("&#"+name+";")
    def handle_data(self,d):
        stripped=d.strip()
        rendered=tr(stripped,self.lang) if stripped and not self.blocked else stripped
        if rendered!=stripped:
            self.output.append(d.replace(stripped,escape(rendered),1))
        else:
            self.output.append(d)

def localize(markup):
    lang=LOCALE.get()
    if lang=="en": return markup
    transformer=TranslateText(lang)
    transformer.feed(markup)
    transformer.close()
    return "".join(transformer.output)
