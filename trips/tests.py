import os
import shutil
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

from django.conf import settings
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.utils import timezone

from accounts.models import UserProfile
from accounts.services import demo_user
from trips.models import CheckIn, Contact, LocationFix, SafetySession, SessionContact, TripAudio, TripScore
from trips.explain import explain_score
from trips.summary import trip_summary
from trips.monitor import adjust_for_pattern, decides, lab_rows, miles_from_path, probability, signals_from_fixes
from trips.routing import directions_from_steps, places_from_payload
from trips.safe_places import is_open, places_from_elements


class MonitorTests(TestCase):
    def test_sample_cases_follow_the_thresholds(self):
        rows = {row["name"]: row for row in lab_rows()}
        coffee = rows["Normal coffee byway"]["probability"]
        bus = rows["Late bus wait"]["probability"]
        stopped = rows["Long stop off-route"]["probability"]
        wrong = rows["Wrong-direction trip"]["probability"]

        self.assertFalse(decides(coffee, "cautious")[0])
        self.assertTrue(decides(bus, "cautious")[0])
        self.assertFalse(decides(bus, "balanced")[0])
        self.assertFalse(decides(bus, "calm")[0])
        self.assertTrue(decides(stopped, "calm")[0])
        self.assertTrue(decides(wrong, "balanced")[0])
        self.assertGreater(bus, coffee)
        self.assertLess(bus, stopped)

    def test_a_long_stop_without_a_route_counts_as_late(self):
        now = timezone.now()

        class Fix:
            def __init__(self, recorded_at):
                self.latitude = 40.11
                self.longitude = -88.23
                self.recorded_at = recorded_at

        signals = signals_from_fixes([Fix(now - timedelta(minutes=25)), Fix(now)])
        self.assertFalse(signals["route_ready"])
        self.assertGreaterEqual(signals["stop_minutes"], 20)
        self.assertEqual(signals["eta_slip_minutes"], signals["stop_minutes"])
        chance = probability(
            [
                signals["route_deviation_miles"],
                signals["stop_minutes"],
                signals["eta_slip_minutes"],
                signals["movement_mph"],
            ]
        )
        self.assertTrue(decides(chance, "balanced")[0])

    def test_explanation_falls_back_when_the_language_api_is_down(self):
        signals = {
            "route_deviation_miles": 1.2,
            "stop_minutes": 1,
            "eta_slip_minutes": 20,
            "movement_mph": 3,
        }
        with patch.dict(
            os.environ,
            {"BYWAY_LLM_API_KEY": "test-key", "BYWAY_LLM_BASE_URL": "http://127.0.0.1:9"},
        ):
            text = explain_score(signals, 0.86, "Main Library")
        self.assertIn("off the route", text)
        self.assertIn("You decide the next step.", text)
        self.assertNotIn("test-key", text)

    def test_trip_summary_falls_back_when_the_language_api_is_down(self):
        user = demo_user()
        session = SafetySession.objects.create(
            user=user,
            trip_type="walk",
            destination="Main Library",
            monitoring="balanced",
        )
        with patch.dict(
            os.environ,
            {"BYWAY_GROQ_API_KEY": "test-key", "BYWAY_GROQ_BASE_URL": "http://127.0.0.1:9"},
        ):
            text = trip_summary(session)
        self.assertIn("Main Library", text)
        self.assertIn("No audio was recorded.", text)
        self.assertNotIn("test-key", text)

    def test_distance_from_a_route(self):
        path = [[40.11, -88.24], [40.11, -88.22]]
        self.assertLess(miles_from_path(40.11, -88.23, path), 0.05)
        self.assertAlmostEqual(miles_from_path(40.1245, -88.23, path), 1.0, delta=0.15)

    def test_bad_signals_are_rejected(self):
        with self.assertRaises(ValueError):
            probability([1, 2, 3])

    def test_a_familiar_pattern_lowers_the_score_and_a_break_raises_it(self):
        signals = {"stop_minutes": 4, "route_deviation_miles": 0.1}
        usual = [
            {"stop_minutes": 4, "route_deviation_miles": 0.05, "trip_type": "cycle", "destination": "Main Library"},
            {"stop_minutes": 5, "route_deviation_miles": 0.1, "trip_type": "cycle", "destination": "Main Library"},
        ]
        raw = probability([0.1, 4, 1, 12])
        lower, familiar = adjust_for_pattern(raw, signals, usual)
        self.assertLess(lower, raw)
        self.assertIn("usual trips", familiar)

        unusual_signals = {"stop_minutes": 20, "route_deviation_miles": 0.1}
        higher, broken = adjust_for_pattern(raw, unusual_signals, usual)
        self.assertGreater(higher, raw)
        self.assertIn("farther from your usual trips", broken)

        unchanged, waiting = adjust_for_pattern(raw, unusual_signals, usual[:1])
        self.assertEqual(unchanged, raw)
        self.assertIn("Two scored trips", waiting)

    def test_previous_trips_change_the_saved_score(self):
        user = demo_user()
        self.client.force_login(user)
        for index in range(2):
            past = SafetySession.objects.create(
                user=user,
                trip_type="cycle",
                destination="Main Library",
                monitoring="balanced",
                status="ended",
            )
            TripScore.objects.create(
                session=past,
                probability=0.1,
                threshold=0.5,
                anomaly=False,
                route_deviation_miles=0.05,
                stop_minutes=4,
                eta_slip_minutes=1,
                movement_mph=12,
                model_name="logistic-regression-dev-v1",
            )
        session = SafetySession.objects.create(
            user=user,
            trip_type="cycle",
            destination="Main Library",
            monitoring="cautious",
        )
        earlier = timezone.now() - timedelta(minutes=4)
        first = LocationFix.objects.create(session=session, latitude=40.11, longitude=-88.22)
        LocationFix.objects.filter(pk=first.pk).update(recorded_at=earlier)
        LocationFix.objects.create(session=session, latitude=40.1102, longitude=-88.2202)
        response = self.client.post(f"/sessions/{session.id}/score/")
        self.assertEqual(response.status_code, 302)
        score = session.scores.get()
        self.assertIn("usual trips", score.pattern_note)
        self.assertIn("2 previous trips", score.pattern_note)
        page = self.client.get(response.url)
        self.assertContains(page, "usual trips")


class AccountAccessTests(TestCase):
    def test_home_requires_sign_in(self):
        response = self.client.get("/home/")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/?next=", response.url)

    def test_demo_mode_keeps_existing_contacts(self):
        Contact.objects.create(name="Sam Ellis", phone="3125550198")
        response = self.client.post("/", {"demo": "1"})
        self.assertRedirects(response, "/home/")
        self.assertEqual(Contact.objects.get(name="Sam Ellis").user.username, "maya")

    def test_one_account_cannot_open_another_trip(self):
        owner = User.objects.create_user("owner", password="byway-owner-pass")
        other = User.objects.create_user("other", password="byway-other-pass")
        session = SafetySession.objects.create(
            user=owner,
            trip_type="walk",
            destination="Main Library",
            monitoring="cautious",
        )
        self.client.force_login(other)
        response = self.client.get(f"/sessions/{session.id}/")
        self.assertEqual(response.status_code, 404)

    def test_score_needs_two_location_updates(self):
        user = demo_user()
        self.client.force_login(user)
        session = SafetySession.objects.create(
            user=user,
            trip_type="walk",
            destination="Main Library",
            monitoring="cautious",
        )
        response = self.client.get(f"/sessions/{session.id}/score.json")
        self.assertEqual(response.status_code, 400)

    def test_a_trip_summary_can_be_reviewed_on_the_trip(self):
        user = demo_user()
        self.client.force_login(user)
        session = SafetySession.objects.create(
            user=user,
            trip_type="walk",
            destination="Main Library",
            monitoring="balanced",
        )
        contact = Contact.objects.create(user=user, name="Priya Shah", phone="3125550198")
        SessionContact.objects.create(session=session, contact=contact)
        TripScore.objects.create(
            session=session,
            probability=0.21,
            threshold=0.5,
            anomaly=False,
            route_deviation_miles=0.1,
            stop_minutes=2,
            eta_slip_minutes=0,
            movement_mph=3,
            model_name="logistic-regression-dev-v1",
            explanation="The trip to Main Library is close to the planned route. The score is 0.21. You decide the next step.",
        )
        live = self.client.get(f"/sessions/{session.id}/")
        self.assertNotContains(live, "AI summary")
        session.status = "ended"
        session.save(update_fields=["status"])
        page = self.client.get(f"/sessions/{session.id}/")
        self.assertContains(page, "View AI summary")
        with patch.dict(os.environ, {"BYWAY_GROQ_API_KEY": ""}):
            saved = self.client.post(f"/sessions/{session.id}/summary/")
        self.assertRedirects(saved, f"/sessions/{session.id}/?summary=1")
        session.refresh_from_db()
        self.assertIn("Main Library", session.ai_summary)
        self.assertIn("close to the planned route", session.ai_summary)
        self.assertNotIn("3125550198", session.ai_summary)
        shown = self.client.get(saved.url)
        self.assertContains(shown, "close to the planned route")
        self.assertContains(shown, "not sent to a contact")
        self.assertNotContains(shown, "3125550198")

    def test_an_ended_trip_shows_its_summary_without_a_profile_switch(self):
        user = demo_user()
        self.client.force_login(user)
        profile = UserProfile.load(user)
        profile.summary = "off"
        profile.save()
        session = SafetySession.objects.create(
            user=user,
            trip_type="walk",
            destination="Main Library",
            monitoring="balanced",
            ai_summary="Walk to Main Library. This trip is still active.",
            status="ended",
        )
        page = self.client.get(f"/sessions/{session.id}/")
        self.assertContains(page, "This trip is still active.")
        self.assertNotContains(page, "Review first")
        self.assertNotContains(page, "AI summary is off")

    def test_a_long_stop_can_open_a_check_in(self):
        user = demo_user()
        self.client.force_login(user)
        session = SafetySession.objects.create(
            user=user,
            trip_type="walk",
            destination="Main Library",
            monitoring="cautious",
        )
        earlier = timezone.now() - timedelta(minutes=25)
        first = LocationFix.objects.create(session=session, latitude=40.11, longitude=-88.22)
        LocationFix.objects.filter(pk=first.pk).update(recorded_at=earlier)
        LocationFix.objects.create(session=session, latitude=40.11, longitude=-88.22)
        response = self.client.post(f"/sessions/{session.id}/score/")
        self.assertEqual(response.status_code, 302)
        self.assertIn("notify=1", response.url)
        self.assertEqual(session.checkins.count(), 1)
        self.assertTrue(session.scores.filter(anomaly=True).exists())


class PlaceSearchTests(TestCase):
    def test_place_results_keep_a_name_and_pin(self):
        places = places_from_payload(
            [
                {
                    "lat": "40.1",
                    "lon": "-88.2",
                    "name": "Main Library",
                    "display_name": "Main Library, Urbana",
                },
                {"lat": "nope", "lon": "-88.2", "name": "Bad"},
                "skip",
            ]
        )
        self.assertEqual(len(places), 1)
        self.assertEqual(places[0]["name"], "Main Library")
        self.assertAlmostEqual(places[0]["latitude"], 40.1)

    def test_a_new_trip_offers_cycle_with_the_other_labels(self):
        self.client.force_login(demo_user())
        page = self.client.get("/sessions/new/")
        self.assertContains(page, ">Walk<")
        self.assertContains(page, ">Cycle<")
        self.assertContains(page, ">Transit<")
        self.assertContains(page, ">Rideshare<")
        self.assertNotContains(page, ">Run<")
        self.assertNotContains(page, ">Date<")
        self.assertNotContains(page, ">Travel<")
        self.assertNotContains(page, 'value="Main Library"')
        self.assertContains(page, 'name="destination"')
        empty = self.client.post(
            "/sessions/start/",
            {"trip_type": "walk", "destination": "   ", "monitoring": "balanced"},
        )
        self.assertEqual(empty.status_code, 200)
        self.assertContains(empty, "Add a destination.")
        self.assertEqual(SafetySession.objects.count(), 0)
        safe = self.client.get("/sessions/safe-nearby/")
        self.assertContains(safe, ">Cycle<")
        self.client.post(
            "/sessions/start/",
            {"trip_type": "cycle", "destination": "Main Library", "monitoring": "balanced"},
        )
        self.assertEqual(SafetySession.objects.latest("id").trip_type, "cycle")
        self.client.post(
            "/sessions/start/",
            {"trip_type": "run", "destination": "Main Library", "monitoring": "balanced"},
        )
        self.assertEqual(SafetySession.objects.latest("id").trip_type, "walk")

    def test_a_chosen_place_is_saved_on_the_trip(self):
        user = demo_user()
        self.client.force_login(user)
        response = self.client.post(
            "/sessions/start/",
            {
                "trip_type": "walk",
                "destination": "Main Library",
                "monitoring": "balanced",
                "place_label": "Main Library",
                "place_latitude": "40.1047",
                "place_longitude": "-88.2290",
            },
        )
        self.assertEqual(response.status_code, 302)
        session = SafetySession.objects.latest("id")
        self.assertAlmostEqual(session.destination_latitude, 40.1047)
        self.assertAlmostEqual(session.destination_longitude, -88.229)

    def test_a_place_label_must_match_the_destination(self):
        user = demo_user()
        self.client.force_login(user)
        self.client.post(
            "/sessions/start/",
            {
                "trip_type": "walk",
                "destination": "Main Library",
                "monitoring": "balanced",
                "place_label": "Somewhere else",
                "place_latitude": "40.1047",
                "place_longitude": "-88.2290",
            },
        )
        session = SafetySession.objects.latest("id")
        self.assertIsNone(session.destination_latitude)

    def test_a_safe_place_sets_the_destination(self):
        user = demo_user()
        self.client.force_login(user)
        response = self.client.post(
            "/sessions/start/",
            {
                "trip_type": "walk",
                "destination": "Main Library",
                "monitoring": "balanced",
                "safe_place": "police",
                "place_label": "Main Library",
                "place_latitude": "1",
                "place_longitude": "2",
            },
        )
        self.assertEqual(response.status_code, 302)
        session = SafetySession.objects.latest("id")
        self.assertEqual(session.destination, "Campus Police")
        self.assertAlmostEqual(session.destination_latitude, 40.113156)
        self.assertAlmostEqual(session.destination_longitude, -88.224792)

    def test_place_search_returns_matches(self):
        user = demo_user()
        self.client.force_login(user)
        found = [
            {
                "name": "Main Library",
                "label": "Main Library, Urbana",
                "latitude": 40.1,
                "longitude": -88.2,
            }
        ]
        with patch("trips.views.search_places", return_value=found):
            response = self.client.get("/sessions/places/", {"q": "library"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["places"][0]["name"], "Main Library")


class OpenPlaceTests(TestCase):
    def test_opening_hours_use_the_current_moment(self):
        chicago = ZoneInfo("America/Chicago")
        monday_evening = datetime(2026, 11, 16, 18, 34, tzinfo=chicago)
        sunday_evening = datetime(2026, 11, 15, 18, 0, tzinfo=chicago)
        saturday_night = datetime(2026, 11, 21, 1, 0, tzinfo=chicago)
        self.assertTrue(is_open("24/7", monday_evening))
        self.assertFalse(is_open("Mo-Fr 09:00-17:00", monday_evening))
        self.assertTrue(is_open("Mo-Fr 09:00-20:00; Sa 09:00-18:00; Su closed", monday_evening))
        self.assertFalse(is_open("Mo-Fr 08:00-12:30, 13:00-20:00", monday_evening.replace(hour=12, minute=45)))
        self.assertTrue(is_open("Mo-Fr 08:00-12:30, 13:00-20:00", monday_evening.replace(hour=13, minute=15)))
        self.assertTrue(is_open("Mo-Th 08:00-24:00; Fr 08:00-18:00; Sa 10:00-17:00, Su 13:00-24:00", sunday_evening))
        self.assertTrue(is_open("Fr 22:00-02:00", saturday_night))
        self.assertIsNone(is_open("", monday_evening))
        self.assertIsNone(is_open("ask at the desk", monday_evening))

    def test_a_close_open_store_beats_a_distant_station(self):
        moment = datetime(2026, 11, 16, 18, 34, tzinfo=ZoneInfo("America/Chicago"))
        places = places_from_elements(
            [
                {
                    "lat": 40.128,
                    "lon": -88.2272,
                    "tags": {"amenity": "police", "name": "Far Station"},
                },
                {
                    "lat": 40.112,
                    "lon": -88.2272,
                    "tags": {"amenity": "pharmacy", "name": "Near Pharmacy", "opening_hours": "Mo-Fr 09:00-20:00"},
                },
                {
                    "lat": 40.111,
                    "lon": -88.2272,
                    "tags": {"amenity": "clinic", "name": "Closed Clinic", "opening_hours": "Mo-Fr 09:00-17:00"},
                },
            ],
            40.1106,
            -88.2272,
            moment,
        )
        self.assertEqual([place["name"] for place in places], ["Near Pharmacy", "Far Station"])

    def test_open_restaurants_and_supermarkets_are_included(self):
        moment = datetime(2026, 11, 16, 18, 34, tzinfo=ZoneInfo("America/Chicago"))
        places = places_from_elements(
            [
                {
                    "lat": 40.1115,
                    "lon": -88.2272,
                    "tags": {"amenity": "restaurant", "name": "Open Noodle", "opening_hours": "Mo-Su 11:00-21:00"},
                },
                {
                    "lat": 40.1112,
                    "lon": -88.2272,
                    "tags": {"shop": "supermarket", "name": "Open Market", "opening_hours": "Mo-Su 08:00-22:00"},
                },
                {
                    "lat": 40.1118,
                    "lon": -88.2272,
                    "tags": {"amenity": "fast_food", "name": "Open Counter", "opening_hours": "Mo-Su 10:00-22:00"},
                },
                {
                    "lat": 40.1110,
                    "lon": -88.2272,
                    "tags": {"amenity": "restaurant", "name": "Closed Kitchen", "opening_hours": "Mo-Fr 09:00-17:00"},
                },
                {
                    "lat": 40.1108,
                    "lon": -88.2272,
                    "tags": {"amenity": "cafe", "name": "No Hours Cafe"},
                },
            ],
            40.1106,
            -88.2272,
            moment,
        )
        names = [place["name"] for place in places]
        self.assertEqual(names, ["Open Market", "Open Noodle", "Open Counter"])
        self.assertIn("Supermarket", places[0]["label"])
        self.assertIn("Open to the public", places[0]["label"])
        self.assertIn("Restaurant", places[1]["label"])
        self.assertGreater(places[0]["score"], places[1]["score"])

    def test_places_are_ranked_by_safety_and_distance(self):
        moment = datetime(2026, 11, 16, 18, 34, tzinfo=ZoneInfo("America/Chicago"))
        places = places_from_elements(
            [
                {
                    "lat": 40.1120,
                    "lon": -88.2272,
                    "tags": {"amenity": "police", "name": "Near Station"},
                },
                {
                    "lat": 40.1115,
                    "lon": -88.2272,
                    "tags": {"amenity": "restaurant", "name": "Open Noodle", "opening_hours": "Mo-Su 11:00-21:00"},
                },
                {
                    "lat": 40.1230,
                    "lon": -88.2272,
                    "tags": {"amenity": "police", "name": "Far Station"},
                },
            ],
            40.1106,
            -88.2272,
            moment,
        )
        self.assertEqual([place["name"] for place in places], ["Near Station", "Open Noodle", "Far Station"])
        self.assertIn("Higher safety, staffed", places[0]["label"])
        self.assertIn("Open to the public", places[1]["label"])
        self.assertGreater(places[0]["safety"], places[1]["safety"])
        self.assertLess(places[1]["miles"], places[2]["miles"])
        self.assertGreater(places[1]["score"], places[2]["score"])

    def test_turn_instructions_name_the_street_and_the_arrival(self):
        steps = directions_from_steps(
            [
                {
                    "distance": 180,
                    "name": "West Springfield Avenue",
                    "maneuver": {"type": "depart", "modifier": "east"},
                },
                {
                    "distance": 90,
                    "name": "South Vine Street",
                    "maneuver": {"type": "turn", "modifier": "right"},
                },
                {"distance": 0, "name": "", "maneuver": {"type": "arrive"}},
            ],
            "Urbana Police Department",
        )
        self.assertEqual(steps[0]["text"], "Head east on West Springfield Avenue")
        self.assertEqual(steps[1]["text"], "Turn right onto South Vine Street")
        self.assertEqual(steps[2]["text"], "Arrive at Urbana Police Department")
        self.assertTrue(steps[0]["distance"].endswith("mi"))
        self.assertTrue(steps[1]["distance"].endswith("ft"))

    def test_safe_places_wait_for_a_live_location(self):
        self.client.force_login(demo_user())
        with patch("trips.views.nearby_open_places") as search:
            response = self.client.get("/sessions/safe-nearby/")
        self.assertEqual(response.status_code, 200)
        search.assert_not_called()
        self.assertContains(response, 'id="safe-find"')
        self.assertContains(response, "Finding places")
        self.assertContains(response, 'id="safe-find-busy"')
        self.assertContains(response, 'id="safe-find-share" type="button" hidden')
        self.assertContains(response, "bywayLocate")
        home = self.client.get("/home/")
        self.assertContains(home, 'data-ask-location="start"')
        self.assertContains(home, 'data-ask-location="safe"')
        self.assertContains(response, "Closer places rank higher.")
        self.assertContains(response, "Safe spaces near you")
        self.assertNotContains(response, "401 W Springfield Ave, Urbana")

    def test_a_safe_trip_always_uses_cautious_monitoring(self):
        user = demo_user()
        self.client.force_login(user)
        profile = user.profile
        profile.monitoring = "calm"
        profile.save(update_fields=["monitoring"])
        page = self.client.get("/sessions/safe-nearby/")
        self.assertNotContains(page, "Somewhere safe always uses the highest monitoring level")
        self.assertNotContains(page, "Pick a place. The route starts from where you are.")
        self.assertContains(page, 'name="monitoring" value="cautious"')
        self.assertContains(page, 'name="safe_trip" value="1"')
        self.assertNotContains(page, 'name="monitoring" value="balanced"')
        self.assertNotContains(page, 'name="monitoring" value="calm"')

        response = self.client.post(
            "/sessions/start/",
            {
                "trip_type": "walk",
                "destination": "Target",
                "monitoring": "calm",
                "safe_trip": "1",
                "place_label": "Target",
                "place_latitude": "40.11",
                "place_longitude": "-88.23",
            },
        )
        self.assertEqual(response.status_code, 302)
        session = SafetySession.objects.latest("id")
        self.assertEqual(session.monitoring, "cautious")

        ordinary = self.client.post(
            "/sessions/start/",
            {"trip_type": "walk", "destination": "Main Library", "monitoring": "calm"},
        )
        self.assertEqual(ordinary.status_code, 302)
        self.assertEqual(SafetySession.objects.latest("id").monitoring, "calm")

    def test_a_safe_trip_shares_location_with_the_preferred_contact(self):
        user = demo_user()
        self.client.force_login(user)
        priya = Contact.objects.create(user=user, name="Priya", phone="2175550101")
        lena = Contact.objects.create(user=user, name="Lena", phone="2175550102")
        priya.custom_rules = True
        priya.share_location = False
        priya.send_alert = False
        priya.save()
        page = self.client.get("/sessions/safe-nearby/")
        self.assertContains(page, "shares your location with your preferred contact")
        self.assertContains(page, f'value="{priya.id}" data-name="Priya" checked')
        self.assertNotContains(page, f'value="{lena.id}" data-name="Lena" checked')
        self.assertContains(page, "Preferred")

        response = self.client.post(
            "/sessions/start/",
            {
                "trip_type": "walk",
                "destination": "Target",
                "safe_trip": "1",
                "place_label": "Target",
                "place_latitude": "40.11",
                "place_longitude": "-88.23",
            },
        )
        self.assertEqual(response.status_code, 302)
        session = SafetySession.objects.latest("id")
        self.assertTrue(session.safe_trip)
        self.assertEqual(list(session.members.values_list("contact_id", flat=True)), [priya.id])
        ping = session.pings.get()
        self.assertTrue(ping.shared_location)
        self.assertFalse(ping.sent_alert)
        self.assertIn("location sharing started", ping.message)
        priya.refresh_from_db()
        self.assertFalse(priya.share_location)

        with patch("trips.views.ensure_route"):
            moved = self.client.post(
                f"/sessions/{session.id}/location/",
                {"latitude": "40.11", "longitude": "-88.22", "accuracy": "12"},
            )
        self.assertEqual(moved.status_code, 200)
        ping.refresh_from_db()
        self.assertIn("40.11000", ping.message)

        ordinary = self.client.post(
            "/sessions/start/",
            {"trip_type": "walk", "destination": "Main Library", "monitoring": "balanced"},
        )
        self.assertEqual(ordinary.status_code, 302)
        plain = SafetySession.objects.latest("id")
        self.assertFalse(plain.safe_trip)
        self.assertEqual(plain.members.count(), 0)
        self.assertEqual(plain.pings.count(), 0)

    def test_two_missed_safe_checkins_message_the_contact_and_open_unsafe_mode(self):
        user = demo_user()
        self.client.force_login(user)
        priya = Contact.objects.create(user=user, name="Priya", phone="2175550101")
        session = SafetySession.objects.create(
            user=user,
            trip_type="walk",
            destination="Target",
            monitoring="cautious",
            safe_trip=True,
            destination_latitude=40.11,
            destination_longitude=-88.23,
        )
        SessionContact.objects.create(session=session, contact=priya)
        self.addCleanup(
            lambda: shutil.rmtree(Path(settings.BASE_DIR) / "recordings" / str(session.id), ignore_errors=True)
        )
        CheckIn.objects.create(
            session=session,
            number=1,
            deadline=timezone.now() - timedelta(seconds=1),
        )
        first = self.client.post(f"/sessions/{session.id}/miss/")
        self.assertRedirects(first, f"/sessions/{session.id}/?notify=1")
        session.refresh_from_db()
        self.assertEqual(session.missed_checkins, 1)
        self.assertFalse(session.recording)
        self.assertEqual(session.pings.count(), 0)

        second_checkin = session.open_checkin()
        second_checkin.deadline = timezone.now() - timedelta(seconds=1)
        second_checkin.save(update_fields=["deadline"])
        again = self.client.post(f"/sessions/{session.id}/miss/")
        self.assertRedirects(again, f"/sessions/unsafe/?return_session={session.id}")
        session.refresh_from_db()
        self.assertEqual(session.missed_checkins, 2)
        self.assertTrue(session.escalated)
        self.assertTrue(session.recording)
        self.assertTrue(session.unsafe_active)
        ping = session.pings.get()
        self.assertIn("two check-ins were missed", ping.message)
        self.assertTrue(ping.sent_alert)
        self.assertTrue(ping.shared_location)

        page = self.client.get(f"/sessions/unsafe/?return_session={session.id}")
        self.assertContains(page, "Unsafe Mode Active")
        self.assertContains(page, "Priya")
        self.assertContains(page, "MediaRecorder")
        self.assertContains(page, "A phone text is not sent yet.")
        self.assertNotContains(page, "Sample timer")

        saved = self.client.post(
            f"/sessions/{session.id}/recording/",
            {"audio": SimpleUploadedFile("clip.webm", b"audio-bytes", content_type="audio/webm")},
        )
        self.assertEqual(saved.status_code, 200)
        self.assertEqual(TripAudio.objects.filter(session=session).count(), 1)

        ended = self.client.post(f"/sessions/{session.id}/unsafe-end/")
        self.assertRedirects(ended, f"/sessions/{session.id}/")
        session.refresh_from_db()
        self.assertFalse(session.recording)
        self.assertFalse(session.unsafe_active)
        live = self.client.get(f"/sessions/{session.id}/")
        self.assertContains(live, "two check-ins were missed")
        blocked = self.client.post(
            f"/sessions/{session.id}/recording/",
            {"audio": SimpleUploadedFile("clip.webm", b"audio-bytes", content_type="audio/webm")},
        )
        self.assertEqual(blocked.status_code, 409)

    def test_a_normal_trip_stays_on_the_trip_after_two_missed_checkins(self):
        user = demo_user()
        self.client.force_login(user)
        priya = Contact.objects.create(user=user, name="Priya", phone="2175550101")
        session = SafetySession.objects.create(
            user=user,
            trip_type="walk",
            destination="Main Library",
            monitoring="balanced",
            destination_latitude=40.1047,
            destination_longitude=-88.229,
        )
        SessionContact.objects.create(session=session, contact=priya)
        CheckIn.objects.create(
            session=session,
            number=1,
            deadline=timezone.now() - timedelta(seconds=1),
        )
        self.client.post(f"/sessions/{session.id}/miss/")
        second_checkin = session.open_checkin()
        second_checkin.deadline = timezone.now() - timedelta(seconds=1)
        second_checkin.save(update_fields=["deadline"])
        again = self.client.post(f"/sessions/{session.id}/miss/")
        self.assertRedirects(again, f"/sessions/{session.id}/")
        session.refresh_from_db()
        self.assertTrue(session.escalated)
        self.assertFalse(session.recording)
        self.assertFalse(session.unsafe_active)
        self.assertIn("two check-ins were missed", session.pings.get().message)

    def test_a_safe_trip_checkin_has_no_get_me_out(self):
        user = demo_user()
        self.client.force_login(user)
        session = SafetySession.objects.create(
            user=user,
            trip_type="walk",
            destination="Target",
            monitoring="cautious",
            safe_trip=True,
            destination_latitude=40.11,
            destination_longitude=-88.23,
        )
        CheckIn.objects.create(
            session=session,
            number=1,
            deadline=timezone.now() + timedelta(minutes=1),
        )
        page = self.client.get(f"/sessions/{session.id}/")
        self.assertContains(page, "I’m Okay")
        self.assertContains(page, "Keep Monitoring")
        self.assertContains(page, "Activate Unsafe Mode")
        self.assertNotContains(page, "Get Me Out")
        stayed = self.client.post(f"/sessions/{session.id}/answer/", {"next": "places"})
        self.assertRedirects(stayed, f"/sessions/{session.id}/")
        self.assertIsNotNone(session.open_checkin())

    def test_safe_search_requires_a_location(self):
        self.client.force_login(demo_user())
        response = self.client.post("/sessions/safe-nearby/search/", {"latitude": "nope"})
        self.assertEqual(response.status_code, 400)


class GroupInviteTests(TestCase):
    def test_group_mode_invites_contacts_and_a_named_person(self):
        user = demo_user()
        self.client.force_login(user)
        priya = Contact.objects.create(user=user, name="Priya", phone="2175550101")
        home = self.client.get("/home/")
        self.assertContains(home, 'href="/sessions/group/invite/"')

        page = self.client.get("/sessions/group/invite/")
        self.assertContains(page, "Invite your group")
        self.assertContains(page, "Priya")
        self.assertContains(page, 'name="phone"')
        self.assertNotContains(page, "Illini Union")
        self.assertNotContains(page, "Find places")
        self.assertNotContains(page, "Search for a place")
        self.assertNotContains(page, ">Lena<")
        self.assertNotContains(page, ">Camille<")
        self.assertNotContains(page, "Open the outing")
        self.assertContains(page, "Invite someone to open the outing")
        self.assertContains(page, "A phone text is not sent.")
        blocked = self.client.get("/sessions/group/")
        self.assertRedirects(blocked, "/sessions/group/invite/")

        missing = self.client.post("/sessions/group/invite/", {"name": "Jules"}, follow=True)
        self.assertContains(missing, "Add a name and a phone number.")

        sent = self.client.post(
            "/sessions/group/invite/",
            {"contact_id": priya.id},
            follow=True,
        )
        self.assertContains(sent, "Invite saved.")
        self.assertContains(sent, "Invited")
        self.assertContains(sent, "Open the outing")
        self.assertNotContains(sent, "Meetup")

        outing = self.client.get("/sessions/group/")
        self.assertContains(outing, "Group outing")
        self.assertContains(outing, "Illini Union")
        self.assertContains(outing, "Main Library")
        self.assertContains(outing, "2 members")
        self.assertContains(outing, "Priya")
        self.assertContains(outing, "40.109392")
        self.assertContains(outing, "40.1038")
        self.assertNotContains(outing, "Girls Night Out")
        self.assertNotContains(outing, "40.111108")
        self.assertNotContains(outing, ">Lena<")
        self.assertNotContains(outing, ">Camille<")
        self.assertContains(outing, "group-map")
        self.assertContains(outing, "not live locations")

    def test_a_place_post_does_not_choose_a_meetup(self):
        user = demo_user()
        self.client.force_login(user)
        priya = Contact.objects.create(user=user, name="Priya", phone="2175550101")
        self.client.post("/sessions/group/invite/", {"contact_id": priya.id})
        saved = self.client.post(
            "/sessions/group/invite/",
            {
                "place_name": "Espresso Royale",
                "place_latitude": "40.1102",
                "place_longitude": "-88.2291",
            },
            follow=True,
        )
        self.assertNotContains(saved, "Meetup saved.")
        self.assertNotContains(saved, "Espresso Royale")
        outing = self.client.get("/sessions/group/")
        self.assertContains(outing, "Illini Union")
        self.assertContains(outing, "Main Library")
        self.assertNotContains(outing, "Espresso Royale")
        self.assertNotContains(outing, "40.1102")

    def test_a_named_invite_needs_a_phone_and_opens_without_a_meetup(self):
        user = demo_user()
        self.client.force_login(user)
        saved = self.client.post(
            "/sessions/group/invite/",
            {"name": "Jules", "phone": "2175550144"},
            follow=True,
        )
        self.assertContains(saved, "Open the outing")
        self.assertContains(saved, "2175550144")
        outing = self.client.get("/sessions/group/")
        self.assertContains(outing, "Illini Union")
        self.assertContains(outing, "Main Library")
        self.assertContains(outing, "2 members")
        self.assertContains(outing, "Jules")
        self.assertContains(outing, "40.1038")
        self.assertNotContains(outing, "2175550144")
        self.assertNotContains(outing, ">Priya<")
        self.assertNotContains(outing, "40.111108")

    def test_a_group_message_stays_with_the_invited_people(self):
        user = demo_user()
        self.client.force_login(user)
        blocked = self.client.post("/sessions/group/message/", {"message": "Hello"})
        self.assertRedirects(blocked, "/sessions/group/invite/")

        priya = Contact.objects.create(user=user, name="Priya", phone="2175550101")
        self.client.post("/sessions/group/invite/", {"contact_id": priya.id})
        self.client.post("/sessions/group/invite/", {"name": "Lena", "phone": "2175550102"})
        empty = self.client.post("/sessions/group/message/", {"message": "   "}, follow=True)
        self.assertContains(empty, "Write a message first.")

        sent = self.client.post(
            "/sessions/group/message/",
            {"message": "I am at the door."},
            follow=True,
        )
        self.assertContains(sent, "I am at the door.")
        self.assertContains(sent, "For Priya and Lena")
        self.assertContains(sent, "A phone text is not sent.")
        self.assertContains(sent, "Share Live Link")
        self.assertContains(sent, "Grainger Library")
        self.assertNotContains(sent, "Sample message")
        self.assertNotContains(sent, ">Camille<")
        self.assertContains(sent, "End session")

    def test_ending_a_trip_stops_location_updates(self):
        user = demo_user()
        self.client.force_login(user)
        session = SafetySession.objects.create(
            user=user,
            trip_type="walk",
            destination="Main Library",
            monitoring="balanced",
        )
        page = self.client.get(f"/sessions/{session.id}/")
        self.assertContains(page, "End session")
        with patch.dict(os.environ, {"BYWAY_GROQ_API_KEY": ""}):
            ended = self.client.post(f"/sessions/{session.id}/end/")
        self.assertRedirects(ended, f"/sessions/{session.id}/?summary=1")
        self.assertIn("Main Library", SafetySession.objects.get(pk=session.id).ai_summary)
        self.assertIn("No audio was recorded.", SafetySession.objects.get(pk=session.id).ai_summary)
        session.refresh_from_db()
        self.assertEqual(session.status, "ended")
        self.assertFalse(session.marked_safe)
        self.assertEqual(session.pings.count(), 0)
        blocked = self.client.post(
            f"/sessions/{session.id}/location/",
            {"latitude": "40.11", "longitude": "-88.23", "accuracy": "12"},
        )
        self.assertEqual(blocked.status_code, 404)
        review = self.client.get(f"/sessions/{session.id}/")
        self.assertContains(review, "Session ended")
        self.assertContains(review, "Location updates have stopped.")

    def test_ending_a_trip_records_checkins_and_what_looked_unusual(self):
        user = demo_user()
        self.client.force_login(user)
        session = SafetySession.objects.create(
            user=user,
            trip_type="walk",
            destination="Main Library",
            monitoring="balanced",
        )
        contact = Contact.objects.create(user=user, name="Priya Shah", phone="3125550198")
        SessionContact.objects.create(session=session, contact=contact)
        CheckIn.objects.create(
            session=session,
            number=1,
            deadline=timezone.now(),
            answered=False,
            response="missed",
        )
        CheckIn.objects.create(
            session=session,
            number=2,
            deadline=timezone.now(),
            answered=True,
            response="okay",
        )
        TripScore.objects.create(
            session=session,
            probability=0.86,
            threshold=0.5,
            anomaly=True,
            route_deviation_miles=1.2,
            stop_minutes=1,
            eta_slip_minutes=20,
            movement_mph=3,
            model_name="logistic-regression-dev-v1",
            explanation="You are about 1.2 miles off the route to Main Library.",
        )
        with patch.dict(os.environ, {"BYWAY_GROQ_API_KEY": ""}):
            ended = self.client.post(f"/sessions/{session.id}/end/")
        self.assertRedirects(ended, f"/sessions/{session.id}/?summary=1")
        session.refresh_from_db()
        self.assertIn("you did not answer", session.ai_summary)
        self.assertIn("you said you were okay", session.ai_summary)
        self.assertIn("off the route", session.ai_summary)
        self.assertNotIn("3125550198", session.ai_summary)

    def test_unsafe_mode_asks_for_a_trip_summary(self):
        user = demo_user()
        self.client.force_login(user)
        session = SafetySession.objects.create(
            user=user,
            trip_type="walk",
            destination="Main Library",
            monitoring="balanced",
        )
        CheckIn.objects.create(
            session=session,
            number=1,
            deadline=timezone.now() + timedelta(minutes=1),
        )
        sent = self.client.post(f"/sessions/{session.id}/answer/", {"response": "unsafe"})
        self.assertRedirects(sent, f"/sessions/unsafe/?return_session={session.id}")
        session.refresh_from_db()
        self.assertTrue(session.unsafe_active)
        self.assertTrue(session.recording)
        self.assertEqual(session.checkins.get().response, "unsafe")
        page = self.client.get(sent.url)
        self.assertNotContains(page, "AI summary")
        self.assertNotContains(page, "Writing a summary of this trip.")
        self.assertContains(page, "MediaRecorder")
        with patch.dict(os.environ, {"BYWAY_GROQ_API_KEY": ""}):
            summary = self.client.post(
                f"/sessions/{session.id}/summary/",
                HTTP_X_REQUESTED_WITH="fetch",
            )
        self.assertEqual(summary.status_code, 200)
        self.assertIn("you activated Unsafe Mode", summary.json()["summary"])
        self.assertIn("Main Library", summary.json()["summary"])

    def test_unsafe_mode_can_start_without_a_trip_and_the_timer_starts_now(self):
        user = demo_user()
        self.client.force_login(user)
        trip = SafetySession.objects.create(
            user=user,
            trip_type="cycle",
            destination="Rose Bowl Tavern",
            monitoring="balanced",
        )
        started = self.client.get("/sessions/unsafe/start/")
        record = SafetySession.objects.get(trip_type="unsafe")
        self.assertRedirects(started, f"/sessions/unsafe/?return_session={record.id}")
        self.assertTrue(record.recording)
        self.assertTrue(record.unsafe_active)
        self.assertLess(timezone.now() - record.recording_started_at, timedelta(minutes=1))
        trip.refresh_from_db()
        self.assertFalse(trip.recording)
        self.assertFalse(trip.unsafe_active)
        again = self.client.get("/sessions/unsafe/start/")
        self.assertRedirects(again, f"/sessions/unsafe/?return_session={record.id}")
        self.assertEqual(SafetySession.objects.filter(trip_type="unsafe").count(), 1)
        page = self.client.get(again.url)
        self.assertContains(page, "00:00")
        self.assertContains(page, "Location saved in Byway")
        self.assertContains(page, "MediaRecorder")
        self.assertNotContains(page, "Sample timer")
        saved = self.client.post(
            f"/sessions/{record.id}/location/",
            {"latitude": "40.11", "longitude": "-88.23", "accuracy": "12"},
        )
        self.assertEqual(saved.status_code, 200)
        self.assertEqual(record.fixes.count(), 1)
        self.assertEqual(record.scores.count(), 0)
        with patch.dict(os.environ, {"BYWAY_GROQ_API_KEY": ""}):
            ended = self.client.post(f"/sessions/{record.id}/unsafe-end/")
        self.assertRedirects(ended, "/trips/")
        record.refresh_from_db()
        self.assertEqual(record.status, "ended")
        self.assertFalse(record.recording)
        self.assertIn("on its own", record.ai_summary)
        self.assertIn("1 point marks the way taken", record.ai_summary)
        trips = self.client.get("/trips/")
        self.assertContains(trips, "Unsafe Mode")
        self.assertNotContains(trips, "Way taken")
        self.assertNotContains(trips, "to Unsafe Mode")
        detail = self.client.get(f"/sessions/{record.id}/record/")
        self.assertContains(detail, "Way taken")
        self.assertContains(detail, "on its own")

    def test_ending_a_group_outing_clears_it(self):
        user = demo_user()
        self.client.force_login(user)
        priya = Contact.objects.create(user=user, name="Priya", phone="2175550101")
        self.client.post("/sessions/group/invite/", {"contact_id": priya.id})
        self.client.post("/sessions/group/message/", {"message": "On my way"})
        outing = self.client.get("/sessions/group/")
        self.assertContains(outing, "End session")
        ended = self.client.post("/sessions/group/end/")
        self.assertRedirects(ended, "/home/")
        self.assertRedirects(self.client.get("/sessions/group/"), "/sessions/group/invite/")

    def test_a_check_in_offers_the_four_next_steps(self):
        user = demo_user()
        self.client.force_login(user)
        session = SafetySession.objects.create(
            user=user,
            trip_type="walk",
            destination="Main Library",
            monitoring="balanced",
        )
        CheckIn.objects.create(
            session=session,
            number=1,
            deadline=timezone.now() + timedelta(minutes=1),
        )
        page = self.client.get(f"/sessions/{session.id}/")
        self.assertContains(page, 'id="checkin-popup"')
        self.assertContains(page, "popup.showModal")
        self.assertContains(page, "I’m Okay")
        self.assertContains(page, "Keep Monitoring")
        self.assertContains(page, "Get Me Out")
        self.assertContains(page, "Activate Unsafe Mode")
        sent = self.client.post(f"/sessions/{session.id}/answer/", {"next": "unsafe"})
        self.assertEqual(sent.status_code, 302)
        self.assertIn("/sessions/unsafe/", sent.url)
        self.assertIn(f"return_session={session.id}", sent.url)
        CheckIn.objects.create(
            session=session,
            number=2,
            deadline=timezone.now() + timedelta(minutes=1),
        )
        places = self.client.post(f"/sessions/{session.id}/answer/", {"next": "places"})
        self.assertEqual(places.status_code, 302)
        self.assertIn("/sessions/safe-nearby/", places.url)
        self.assertIn(f"return_session={session.id}", places.url)
        self.assertIsNone(session.open_checkin())

    def test_a_live_trip_asks_for_the_browser_location(self):
        user = demo_user()
        self.client.force_login(user)
        session = SafetySession.objects.create(
            user=user,
            trip_type="walk",
            destination="Main Library",
            monitoring="balanced",
        )
        page = self.client.get(f"/sessions/{session.id}/")
        self.assertContains(page, "Asking for your location")
        self.assertContains(page, "watchPosition")
        self.assertContains(page, 'id="share-location" type="button" hidden')
        self.assertNotContains(page, "401 W Springfield Ave, Urbana")
        self.assertNotContains(page, "useDemo")

    def test_demo_button_opens_a_check_in(self):
        user = demo_user()
        self.client.force_login(user)
        session = SafetySession.objects.create(
            user=user,
            trip_type="walk",
            destination="Main Library",
            monitoring="balanced",
        )
        response = self.client.post(f"/sessions/{session.id}/demo-checkin/", follow=True)
        self.assertContains(response, "Are you okay?")
        self.assertContains(response, "Sample signals for this demo.")
        self.assertContains(response, "Activate Unsafe Mode")
        self.assertIsNotNone(session.open_checkin())
