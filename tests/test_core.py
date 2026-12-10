from datetime import date
import unittest

from myvienna.accounts.staff_access import allowed
from myvienna.discovery.discovery import normalize_places
from myvienna.discovery.intent_search import categorize, constraints
from myvienna.discovery.recommendations import rank
from myvienna.web.locale_ui import safe_return, tr

class CoreTests(unittest.TestCase):
    def test_staff_roles(self):
        for role in (None, "bookings", "intake"):
            with self.subTest(role=role):
                self.assertFalse(allowed(role, "POST", "/admin/invite"))
                self.assertFalse(allowed(role, "POST", "/pilot/select"))
        self.assertTrue(allowed("owner", "POST", "/admin/invite"))
        self.assertTrue(allowed("bookings", "POST", "/pilot/quote"))
        self.assertTrue(allowed("intake", "GET", "/pilot/business-review"))
        self.assertFalse(allowed("intake", "POST", "/pilot/business-review"))

    def test_intent(self):
        self.assertEqual(categorize("musique live"),"music")
        self.assertEqual(categorize("un mirador en Viena"),"views")
        self.assertEqual(constraints("Mirage Prater"),({"mirage-prater"},None))
        self.assertEqual(constraints("dinner in the 7th district"),(None,7))
        self.assertIsNone(categorize("jazz terrace"))

    def test_private_recommendations_baseline(self):
        places=[dict(id="music",category="music",tags=["music"],name="Concert"),
                dict(id="dining",category="dining",tags=["dining"],name="Restaurant")]
        self.assertEqual(rank(places,[]),[])
        found=rank(places,[dict(tag="music",day=date.today().isoformat())])
        self.assertEqual([(p["id"],reason) for p,reason in found],[("music","music")])

    def test_rating_fallback_and_language(self):
        results=normalize_places({"places":[{"displayName":{"text":"fixture"},"rating":8,
                    "userRatingCount":3,"googleMapsUri":"http://example.invalid"}]})
        self.assertIsNone(results[0]["rating"])
        self.assertTrue(results[0]["maps"].startswith("https://www.google.com/maps/"))
        self.assertEqual(tr("For you","de"),"Für dich")
        self.assertEqual(safe_return("//example.invalid"),"/")
