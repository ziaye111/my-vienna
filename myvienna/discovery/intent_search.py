"""Small multilingual intent recognizer. Query text is not retained."""
import re
import threading
import unicodedata
from collections import Counter

TERMS = {
    "classic": ("coffee house","coffeehouse","traditional cafe","viennese cafe","kaffeehaus","traditionelles cafe",
                "caffe storico","cafe historique","cafe tradicional","cafeteria clasica","cafe clasico"),
    "music": ("live music","jazz","livemusik","live musik","konzert","musica dal vivo","musique live",
              "concert","musica en directo","musica en vivo","concierto"),
    "views": ("scenic view","viewpoint","panoramic view","aussicht","aussichtspunkt","panorama",
              "belvedere panoramico","punto panoramico","point de vue","vue panoramique","mirador","vista panoramica"),
    "outdoor": ("outdoor seating","outdoor dining","terrace","garden restaurant","terrasse","schanigarten",
                "gastgarten","essen im freien","all aperto","terrazza","repas en terrasse","en plein air",
                "terraza","al aire libre"),
    "dining": ("group dinner","group dining","dinner for","gruppenessen","abendessen fur","cena di gruppo",
               "cena per","repas de groupe","diner pour","cena en grupo","cena para"),
    "events": ("dinner show","private event","event venue","private party","private feier","eventlocation","festa privata",
               "evento privato","evenement prive","fete privee","evento privado","fiesta privada"),
    "photo": ("photographer","photography","event photos","fotograf","fotografin","fotografie",
              "fotografo","fotografa","photographe","photographie","fotografia"),
}

def categorize(text):
    if not 1<=len(text)<=160:
        return None
    data=unicodedata.normalize("NFKD",text.casefold())
    data="".join(c for c in data if not unicodedata.combining(c))
    data=" "+" ".join(re.findall(r"[a-z0-9]+",data))+" "
    found={}
    for category, terms in TERMS.items():
        matches=[len(term.split()) for term in terms if " "+term+" " in data]
        if matches:
            found[category]=max(matches)
    if not found:
        return None
    strongest=max(found.values())
    top=[k for k,v in found.items() if v==strongest]
    return top[0] if len(top)==1 else None

class Counters:
    def __init__(self):
        self.lock=threading.Lock()
        self.counts=Counter()
    def record(self,category):
        with self.lock:
            self.counts[category or "no match"]+=1
    def snapshot(self):
        with self.lock:
            return dict(self.counts)


# Only verified catalog slugs are returned; the visitor phrase is never stored.
ALIASES = {
    "mirage-prater": ("mirage","mirage prater"),
    "jazzland": ("jazzland",), "porgy-bess": ("porgy bess","porgy and bess","porgy et bess"),
    "cafe-central": ("cafe central",), "cafe-schwarzenberg": ("cafe schwarzenberg",),
    "kahlenberg": ("kahlenberg",), "gloriette": ("gloriette",),
    "sperling-augarten": ("sperling",), "labstelle-vienna": ("labstelle",),
    "seven-north-vienna": ("seven north",),
}
DISTRICTS = {"innere stadt":1,"leopoldstadt":2,"neubau":7,"hietzing":13,"dobling":19}

def constraints(text):
    if not 1<=len(text)<=160:
        return None,None
    data=unicodedata.normalize("NFKD",text.casefold())
    data="".join(c for c in data if not unicodedata.combining(c))
    data=" "+" ".join(re.findall(r"[a-z0-9]+",data))+" "
    ids={slug for slug,names in ALIASES.items() if any(" "+n+" " in data for n in names)}
    districts={v for name,v in DISTRICTS.items() if " "+name+" " in data}
    for pattern in (r"\b([1-9]|1\d|2[0-3])(?:st|nd|rd|th)? (?:district|bezirk|arrondissement|distretto|distrito)\b",
                    r"\b(?:district|bezirk|arrondissement|distretto|distrito) ([1-9]|1\d|2[0-3])\b"):
        districts.update(int(n) for n in re.findall(pattern,data))
    return ids or None,next(iter(districts)) if len(districts)==1 else None
