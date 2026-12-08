import json

from django.test import TestCase

from accounts.services import demo_user
from trips.models import SafetySession


class MobileApiTests(TestCase):
    def setUp(self):
        self.user = demo_user()

    def test_demo_sign_in_starts_a_session_and_leaves_the_website_in_place(self):
        sign_in = self.client.post(
            "/api/login/",
            data=json.dumps({"demo": True}),
            content_type="application/json",
        )
        self.assertEqual(sign_in.status_code, 200)
        token = sign_in.json()["token"]
        self.assertEqual(sign_in.json()["username"], "maya")

        page = self.client.get("/home/")
        self.assertEqual(page.status_code, 302)

        started = self.client.post(
            "/api/sessions/",
            data=json.dumps(
                {
                    "trip_type": "walk",
                    "destination": "Main Library",
                    "place_label": "Main Library",
                    "place_latitude": 40.1038,
                    "place_longitude": -88.2284,
                    "monitoring": "balanced",
                }
            ),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {token}",
        )
        self.assertEqual(started.status_code, 200)
        body = started.json()
        self.assertEqual(body["destination"], "Main Library")
        self.assertEqual(body["monitoring"], "balanced")
        self.assertFalse(body["safe_trip"])
        session = SafetySession.objects.get(pk=body["id"])
        self.assertEqual(session.user, self.user)
        self.assertEqual(session.destination_latitude, 40.1038)

        safe = self.client.post(
            "/api/sessions/",
            data=json.dumps(
                {
                    "trip_type": "walk",
                    "destination": "Illini Union",
                    "place_label": "Illini Union",
                    "place_latitude": 40.1094,
                    "place_longitude": -88.2272,
                    "safe_trip": True,
                    "monitoring": "calm",
                }
            ),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {token}",
        )
        self.assertEqual(safe.status_code, 200)
        self.assertTrue(safe.json()["safe_trip"])
        self.assertEqual(safe.json()["monitoring"], "cautious")
        self.assertNotIn("Get Me Out", [choice["label"] for choice in (safe.json()["checkin"] or {}).get("choices", [])])
