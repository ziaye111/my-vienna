"""On-demand connectivity check for the three independently verified venue URLs."""
from html.parser import HTMLParser
from urllib.request import build_opener, Request, HTTPSHandler
from myvienna.infra.network_tls import local_tls
from urllib.error import HTTPError, URLError

from myvienna.discovery.discovery import NoRedirect
from myvienna.catalog.referrals import CATALOG

class PageTitle(HTMLParser):
    def __init__(self):
        super().__init__()
        self.in_title = False
        self.title = []

    def handle_starttag(self, tag, attrs):
        if tag == "title" and not self.title:
            self.in_title = True

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False

    def handle_data(self, data):
        if self.in_title:
            self.title.append(data[:300])

def check_venue(venue_id):
    # Use only the exact independently sourced URLs shipped with the app.
    # A browser form or a database record cannot supply a destination.
    venue = next((r for r in CATALOG if r["id"] == venue_id), None)
    if venue is None:
        raise ValueError("Choose a verified venue to check.")
    req = Request(venue["url"], headers={"User-Agent":"MyViennaLocal/1.0", "Accept":"text/html"}, method="GET")
    try:
        # Keep Windows TLS trust and do not follow redirects.
        with build_opener(HTTPSHandler(context=local_tls()),NoRedirect()).open(req, timeout=5) as response:
            status = response.status
            title = None
            if response.headers.get_content_type() == "text/html":
                raw = response.read(64 * 1024)
                parser = PageTitle()
                parser.feed(raw.decode("utf-8", errors="replace"))
                title = " ".join(" ".join(parser.title).split())[:160] or None
            return venue, status, title
    except HTTPError as exc:
        status = exc.code
        exc.close()
        return venue, status, None
    except (OSError, URLError, ValueError):
        return venue, None, None
