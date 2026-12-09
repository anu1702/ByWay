from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from accounts.models import UserProfile
from trips.explain import explain_score
from trips.models import (
    CheckIn,
    Contact,
    ContactPing,
    EscalationSettings,
    LocationFix,
    SafetySession,
    SessionContact,
    TripAudio,
    TripScore,
)
from trips.monitor import (
    MODEL_NAME,
    adjust_for_pattern,
    choose_pattern_history,
    decides,
    lab_rows,
    probability,
    signals_from_fixes,
)
from trips.routing import (
    CAMPUS,
    ensure_destination,
    ensure_route,
    route_summary,
    scoring_route,
    search_places,
    stored_route,
    stored_steps,
)
from trips.safe_places import nearby_open_places
from trips.summary import trip_summary

TRIP_CHOICES = ("walk", "cycle", "transit", "rideshare")
TRIP_LABELS = {
    "walk": "Walk",
    "cycle": "Cycle",
    "transit": "Transit",
    "rideshare": "Rideshare",
    "run": "Run",
    "date": "Date",
    "travel": "Travel",
}

MONITOR_NOTES = {
    "cautious": "Cautious checks in sooner when the trip looks unusual.",
    "balanced": "Balanced is the recommended setting. It flags clear unusual signals.",
    "calm": "Calm waits for stronger unusual signals before a check-in.",
}

MODES = {
    "active": ("trips/session_active.html", "Your trip is active"),
    "checkin": ("trips/session_checkin.html", "Check-in"),
    "unsafe": ("trips/session_unsafe.html", "Unsafe Mode"),
    "places": ("trips/session_places.html", "Get Me Out"),
    "group": ("trips/session_group.html", "Group Mode"),
    "incident": ("trips/session_incident.html", "Incident"),
    "call": ("trips/session_call.html", "Incoming call"),
    "navigate": ("trips/session_navigate.html", "Navigate"),
}

PLACES = [
    {
        "slug": "illini",
        "name": "Illini Union",
        "distance": "0.3 mi",
        "detail": "Open 24/7 · Staffed",
        "open": True,
        "staffed": True,
        "miles": 0.3,
        "latitude": 40.109392,
        "longitude": -88.227221,
    },
    {
        "slug": "police",
        "name": "Campus Police",
        "kind": "police",
        "distance": "0.5 mi",
        "detail": "Open 24/7 · Staffed",
        "open": True,
        "staffed": True,
        "miles": 0.5,
        "latitude": 40.113156,
        "longitude": -88.224792,
    },
    {
        "slug": "cvs",
        "name": "CVS Pharmacy",
        "distance": "0.2 mi",
        "detail": "Open until 11 PM",
        "open": True,
        "staffed": False,
        "miles": 0.2,
        "latitude": 40.109486,
        "longitude": -88.244314,
    },
    {
        "slug": "grainger",
        "name": "Grainger Library",
        "distance": "0.7 mi",
        "detail": "Open until 12 AM",
        "open": True,
        "staffed": False,
        "miles": 0.7,
        "latitude": 40.112474,
        "longitude": -88.226860,
    },
]

CHECKIN_WAIT = timedelta(seconds=30)
DEMO_CHECKIN_KEY = "demo_checkins"

PREVIEW_MODES = [
    ("active", "On track"),
    ("checkin", "Check-in"),
    ("unsafe", "Unsafe"),
    ("places", "Get out"),
    ("group", "Group"),
    ("incident", "Incident"),
]

# Ready spots for an outing. The invite page does not list these.
# Opening the outing assigns one spot to the host and each invited person.
GROUP_SPOTS = (
    {"name": "Illini Union", "latitude": 40.109392, "longitude": -88.227221},
    {"name": "Main Library", "latitude": 40.1038, "longitude": -88.2284},
    {"name": "Grainger Library", "latitude": 40.112474, "longitude": -88.22686},
)
GROUP_INVITE_KEY = "group_invites"
GROUP_MESSAGE_KEY = "group_messages"
GROUP_PLACE_KEY = "group_place"


def _kept_query(request):
    kept = request.GET.copy()
    for key in ("notice", "sent", "ok", "place", "filter", "tab"):
        kept.pop(key, None)
    return kept.urlencode()


def _places(place_filter):
    places = list(PLACES)
    if place_filter == "staffed":
        return [place for place in places if place["staffed"]]
    if place_filter == "closest":
        return sorted(places, key=lambda place: place["miles"])
    return places


def preview_context(request, mode):
    trip = request.GET.get("trip_type", "walk")
    if trip not in TRIP_CHOICES:
        trip = "walk"
    monitoring = request.GET.get("monitoring", "balanced")
    if monitoring not in MONITOR_NOTES:
        monitoring = "balanced"
    destination = (request.GET.get("destination") or "Main Library").strip() or "Main Library"
    if request.user.is_authenticated and "monitoring" not in request.GET:
        monitoring = UserProfile.load(request.user).monitoring
    contacts = list(Contact.objects.filter(user=request.user) if request.user.is_authenticated else [])
    selected_ids = []
    for value in request.GET.getlist("share_with"):
        if value.isdigit():
            selected_ids.append(int(value))
    selected_contacts = [contact for contact in contacts if contact.id in selected_ids]
    if request.GET.get("sos") == "1" and not selected_contacts:
        selected_contacts = contacts
    share_with = ", ".join(contact.name for contact in selected_contacts) or "no one"
    place_filter = request.GET.get("filter", "all")
    if place_filter not in {"all", "open", "staffed", "closest"}:
        place_filter = "all"
    selected = request.GET.get("place", "")
    tab = request.GET.get("tab", "summary")
    if tab not in {"summary", "audio", "location"}:
        tab = "summary"
    return {
        "mode": mode,
        "trip_type": trip,
        "trip_label": TRIP_LABELS[trip],
        "monitoring": monitoring,
        "monitoring_label": monitoring.title(),
        "monitoring_note": MONITOR_NOTES[monitoring],
        "destination": destination,
        "contacts": contacts,
        "selected_ids": selected_ids,
        "share_with": share_with,
        "preview_query": _kept_query(request),
        "ok": request.GET.get("ok") == "1",
        "sent": request.GET.get("sent") == "1",
        "notice": request.GET.get("notice", ""),
        "tab": tab,
        "filter": place_filter,
        "filter_choices": (
            ("all", "All"),
            ("open", "Open now"),
            ("staffed", "Staffed"),
            ("closest", "Closest"),
        ),
        "places": _places(place_filter),
        "selected_place": next((place for place in PLACES if place["slug"] == selected), None),
        "return_session": _return_session(request),
        "modes": PREVIEW_MODES,
    }


def _refresh_checkins(session):
    checkin = session.open_checkin()
    if checkin and checkin.answered is None and timezone.now() >= checkin.deadline:
        _miss_checkin(session, checkin)
        session.refresh_from_db()


def _open_checkin(session):
    if session.escalated or session.open_checkin():
        return None
    number = session.missed_checkins + 1
    return CheckIn.objects.create(
        session=session,
        number=number,
        deadline=timezone.now() + CHECKIN_WAIT,
    )


def _miss_checkin(session, checkin):
    if checkin.answered is not None:
        return
    checkin.answered = False
    checkin.answered_at = timezone.now()
    checkin.response = "missed"
    checkin.save()
    session.missed_checkins += 1
    session.save(update_fields=["missed_checkins"])
    if session.missed_checkins >= 2:
        _escalate(session)
    else:
        _open_checkin(session)


def _preferred_contact(user):
    if user is None:
        return None
    return Contact.objects.filter(user=user).order_by("id").first()


def _rule_source(session, contact):
    if contact.custom_rules:
        return contact
    if session.user_id:
        return EscalationSettings.load(session.user)
    return contact


def _where(session, empty="not available"):
    if session.latitude is None or session.longitude is None:
        return empty
    return f"{session.latitude:.5f}, {session.longitude:.5f}"


def _share_message(session):
    return (
        f"Byway: location sharing started on the way to {session.destination}. "
        f"Live location: {_where(session, 'not available yet')}."
    )


def _start_location_share(session):
    """A somewhere-safe trip shares with the preferred contact as soon as it starts."""
    preferred = _preferred_contact(session.user) if session.user_id else None
    for member in session.members.select_related("contact"):
        contact = member.contact
        source = _rule_source(session, contact)
        share = source.share_location or (preferred is not None and contact.id == preferred.id)
        if not share:
            continue
        ContactPing.objects.create(
            session=session,
            contact=contact,
            shared_location=True,
            sent_alert=False,
            message=_share_message(session),
        )


def _refresh_shared_location(session):
    if not session.safe_trip:
        return
    session.pings.filter(shared_location=True, sent_alert=False).update(message=_share_message(session))


def _escalate(session):
    if session.escalated:
        return
    session.escalated = True
    update_fields = ["escalated"]
    if session.safe_trip:
        session.recording = True
        session.unsafe_active = True
        session.recording_started_at = timezone.now()
        update_fields.extend(["recording", "unsafe_active", "recording_started_at"])
    session.save(update_fields=update_fields)
    preferred = _preferred_contact(session.user) if session.safe_trip and session.user_id else None
    where = _where(session)
    for member in session.members.select_related("contact"):
        contact = member.contact
        source = _rule_source(session, contact)
        forced = preferred is not None and contact.id == preferred.id
        if not forced and not source.share_location and not source.send_alert:
            continue
        share = source.share_location or forced
        alert = source.send_alert or forced
        location_text = where if share else "not shared"
        message = (
            f"Byway: two check-ins were missed on the way to {session.destination}. "
            f"Live location: {location_text}."
        )
        ContactPing.objects.create(
            session=session,
            contact=contact,
            shared_location=share,
            sent_alert=alert,
            message=message,
        )


def _return_session(request):
    value = request.GET.get("return_session", "")
    if not value.isdigit():
        return None
    owned = SafetySession.objects.filter(pk=int(value), status="active")
    if request.user.is_authenticated:
        owned = owned.filter(user=request.user)
    if owned.exists():
        return int(value)
    return None


def _begin_unsafe(session):
    fresh = not session.unsafe_active or session.recording_started_at is None
    session.unsafe_active = True
    session.recording = True
    fields = ["unsafe_active", "recording"]
    if fresh:
        session.recording_started_at = timezone.now()
        fields.append("recording_started_at")
    session.save(update_fields=fields)


def _store_summary(session, user):
    if user is None:
        return ""
    session.ai_summary = trip_summary(session)
    session.save(update_fields=["ai_summary"])
    return session.ai_summary


def _mark_safe(session):
    if session.marked_safe:
        return
    session.marked_safe = True
    session.save(update_fields=["marked_safe"])
    told = []
    for ping in session.pings.select_related("contact").order_by("id"):
        if ping.contact_id in told:
            continue
        told.append(ping.contact_id)
        ContactPing.objects.create(
            session=session,
            contact=ping.contact,
            shared_location=False,
            sent_alert=True,
            message=f"Byway: I am safe on the way to {session.destination}.",
        )


def _session_or_404(session_id, user):
    return get_object_or_404(SafetySession, pk=session_id, status="active", user=user)


def _owned_session(session_id, user):
    return get_object_or_404(SafetySession, pk=session_id, user=user)


def _safe_place(slug):
    return next((place for place in PLACES if place["slug"] == slug), None)


def _chosen_place(request, destination):
    label = (request.POST.get("place_label") or "").strip()[:120]
    if not label or label != destination:
        return None
    try:
        latitude = float(request.POST.get("place_latitude"))
        longitude = float(request.POST.get("place_longitude"))
    except (TypeError, ValueError):
        return None
    if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
        return None
    return latitude, longitude


@login_required
@require_http_methods(["GET"])
def safe_nearby(request):
    return_session = request.GET.get("return_session", "")
    if not return_session.isdigit():
        return_session = ""
    contacts = Contact.objects.filter(user=request.user)
    preferred = _preferred_contact(request.user)
    return render(
        request,
        "trips/safe_nearby.html",
        {
            "contacts": contacts,
            "preferred_id": preferred.id if preferred else None,
            "return_session": return_session,
        },
    )


@login_required
@require_http_methods(["POST"])
def safe_nearby_search(request):
    try:
        latitude = float(request.POST.get("latitude", ""))
        longitude = float(request.POST.get("longitude", ""))
        accuracy = request.POST.get("accuracy", "")
        accuracy_meters = float(accuracy) if accuracy else None
    except ValueError:
        return JsonResponse({"places": [], "error": "Location must be a number."}, status=400)
    if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
        return JsonResponse({"places": [], "error": "That location is not usable."}, status=400)
    if accuracy_meters is not None and accuracy_meters > 1500:
        return JsonResponse(
            {"places": [], "error": "That location is too uncertain. Step outside or nearer a window and try again."}
        )
    last = request.session.get("safe_search_at")
    now = timezone.now().timestamp()
    if last is not None and now - float(last) < 2:
        return JsonResponse({"places": [], "error": "Wait a moment, then search again."}, status=429)
    request.session["safe_search_at"] = now
    found = nearby_open_places(latitude, longitude, timezone.localtime())
    if not found["places"] and found["fallback"]:
        return JsonResponse(
            {
                "places": [],
                "fallback": True,
                "error": "The place search is unavailable. Try again in a moment.",
            }
        )
    return JsonResponse(
        {
            "places": found["places"],
            "fallback": found["fallback"],
            "approximate": accuracy_meters is not None and accuracy_meters > 100,
        }
    )


@login_required
@require_http_methods(["GET"])
def session_start(request):
    return render(request, "trips/session_start.html", preview_context(request, "start"))


@login_required
@require_http_methods(["GET"])
def place_search(request):
    query = (request.GET.get("q") or "").strip()[:120]
    if len(query) < 2:
        return JsonResponse({"places": [], "error": "Type at least two letters."})
    last = request.session.get("place_search_at")
    now = timezone.now().timestamp()
    if last is not None and now - float(last) < 1.1:
        return JsonResponse(
            {"places": [], "error": "Wait a moment, then search again."},
            status=429,
        )
    request.session["place_search_at"] = now
    places = search_places(query)
    if places is None:
        return JsonResponse(
            {
                "places": [],
                "error": "The map search is unavailable. You can still start with the name you typed.",
            }
        )
    return JsonResponse({"places": places})


@login_required
@require_http_methods(["POST"])
def session_begin(request):
    trip = request.POST.get("trip_type", "walk")
    if trip not in TRIP_CHOICES:
        trip = "walk"
    if request.POST.get("safe_trip") == "1":
        monitoring = "cautious"
    else:
        monitoring = request.POST.get("monitoring", "balanced")
        if monitoring not in MONITOR_NOTES:
            monitoring = "balanced"
    safe_trip = request.POST.get("safe_trip") == "1"
    safe = _safe_place(request.POST.get("safe_place", ""))
    if safe:
        destination = safe["name"]
        chosen = (safe["latitude"], safe["longitude"])
    else:
        destination = (request.POST.get("destination") or "").strip()[:120]
        if not destination:
            context = preview_context(request, "start")
            context["error"] = "Add a destination."
            return render(request, "trips/session_start.html", context)
        chosen = _chosen_place(request, destination)
    session = SafetySession.objects.create(
        user=request.user,
        trip_type=trip,
        destination=destination,
        monitoring=monitoring,
        safe_trip=safe_trip,
        destination_latitude=chosen[0] if chosen else None,
        destination_longitude=chosen[1] if chosen else None,
    )
    selected = []
    for value in request.POST.getlist("share_with"):
        if value.isdigit():
            selected.append(int(value))
    if safe_trip:
        preferred = _preferred_contact(request.user)
        if preferred is not None and preferred.id not in selected:
            selected.append(preferred.id)
    for contact in Contact.objects.filter(user=request.user, id__in=selected):
        SessionContact.objects.create(session=session, contact=contact)
    if safe_trip:
        _start_location_share(session)
    return redirect("session_live", session.id)


@login_required
@require_http_methods(["GET"])
def session_live(request, session_id):
    session = _owned_session(session_id, request.user)
    if session.trip_type == "unsafe" and session.status != "active":
        return redirect("unsafe_record", session.id)
    if session.status == "active":
        _refresh_checkins(session)
        session.refresh_from_db()
        if session.unsafe_active:
            return redirect(f"{reverse('session_mode', args=['unsafe'])}?return_session={session.id}")
        ensure_destination(session)
        checkin = session.open_checkin()
    else:
        checkin = None
    share_names = ", ".join(
        session.pings.filter(shared_location=True, sent_alert=False)
        .select_related("contact")
        .order_by("id")
        .values_list("contact__name", flat=True)
    )
    center = (
        [session.destination_latitude, session.destination_longitude]
        if session.destination_latitude is not None
        else [CAMPUS[0], CAMPUS[1]]
    )
    return render(
        request,
        "trips/session_live.html",
        {
            "session": session,
            "checkin": checkin,
            "demo_checkin": _is_demo_checkin(request, checkin),
            "pings": session.pings.select_related("contact"),
            "members": session.members.select_related("contact"),
            "score": session.scores.first(),
            "trip_label": TRIP_LABELS.get(session.trip_type, "Walk"),
            "monitoring_label": session.monitoring.title(),
            "monitoring_note": MONITOR_NOTES.get(session.monitoring, MONITOR_NOTES["balanced"]),
            "notify": request.GET.get("notify") == "1",
            "scored": request.GET.get("scored") == "1",
            "need_location": request.GET.get("need_location") == "1",
            "score_error": request.GET.get("score_error") == "1",
            "route_points": stored_route(session),
            "route_steps": stored_steps(session),
            "route_summary": route_summary(session),
            "map_center": center,
            "destination_point": center if session.destination_latitude is not None else None,
            "page_title": _live_title(session, checkin),
            "pattern_note": _pattern_note(session),
            "share_names": share_names,
            "summary_enabled": True,
            "ai_summary": session.ai_summary,
        },
    )


def _trip_signals(session):
    return signals_from_fixes(session.fixes.all(), **scoring_route(session))


def _pattern_history(session):
    if session.user_id is None:
        return []
    past = (
        SafetySession.objects.filter(user_id=session.user_id, scores__isnull=False)
        .exclude(pk=session.pk)
        .distinct()
        .prefetch_related("scores")
    )
    rows = []
    for other in past:
        scores = list(other.scores.all())
        if not scores:
            continue
        score = scores[0]
        rows.append(
            {
                "trip_type": other.trip_type,
                "destination": other.destination,
                "destination_latitude": other.destination_latitude,
                "destination_longitude": other.destination_longitude,
                "stop_minutes": score.stop_minutes,
                "route_deviation_miles": score.route_deviation_miles,
            }
        )
    return choose_pattern_history(
        {
            "trip_type": session.trip_type,
            "destination": session.destination,
            "destination_latitude": session.destination_latitude,
            "destination_longitude": session.destination_longitude,
        },
        rows,
    )


def _pattern_note(session):
    latest = session.scores.first()
    if latest and latest.pattern_note:
        return latest.pattern_note
    if len(_pattern_history(session)) >= 2:
        return "Your previous trips will shape the next score."
    return "Two scored trips teach Byway your pattern."


def _adjusted_chance(session, signals):
    features = [
        signals["route_deviation_miles"],
        signals["stop_minutes"],
        signals["eta_slip_minutes"],
        signals["movement_mph"],
    ]
    chance = probability(features)
    return adjust_for_pattern(chance, signals, _pattern_history(session))


def _save_score(session, signals):
    chance, note = _adjusted_chance(session, signals)
    anomaly, threshold = decides(chance, session.monitoring)
    TripScore.objects.create(
        session=session,
        probability=chance,
        threshold=threshold,
        anomaly=anomaly,
        route_deviation_miles=signals["route_deviation_miles"],
        stop_minutes=signals["stop_minutes"],
        eta_slip_minutes=signals["eta_slip_minutes"],
        movement_mph=signals["movement_mph"],
        route_ready=signals["route_ready"],
        model_name=MODEL_NAME,
        pattern_note=note,
        explanation=explain_score(signals, chance, session.destination),
    )
    opened = bool(anomaly and _open_checkin(session))
    return chance, opened


def _live_title(session, checkin):
    if session.status != "active":
        return "Session ended"
    if checkin:
        return "Check-in"
    if session.marked_safe:
        return "You're safe"
    if session.escalated:
        return "Contacts pinged"
    return "Your trip is active"


@login_required
@require_http_methods(["POST"])
def session_score(request, session_id):
    session = _session_or_404(session_id, request.user)
    _refresh_checkins(session)
    signals = _trip_signals(session)
    if signals is None:
        return redirect(f"/sessions/{session.id}/?need_location=1")
    try:
        _chance, opened = _save_score(session, signals)
    except ValueError:
        return redirect(f"/sessions/{session.id}/?score_error=1")
    target = redirect("session_live", session.id)
    target["Location"] += "?notify=1" if opened else "?scored=1"
    return target


@login_required
@require_http_methods(["GET"])
def session_score_api(request, session_id):
    session = _session_or_404(session_id, request.user)
    signals = _trip_signals(session)
    if signals is None:
        return JsonResponse(
            {"ok": False, "error": "At least two location updates are required."},
            status=400,
        )
    try:
        chance, note = _adjusted_chance(session, signals)
    except ValueError:
        return JsonResponse({"ok": False, "error": "The signals could not be scored."}, status=400)
    anomaly, threshold = decides(chance, session.monitoring)
    return JsonResponse(
        {
            "ok": True,
            "model": MODEL_NAME,
            "probability": round(chance, 4),
            "threshold": threshold,
            "monitoring": session.monitoring,
            "decision": "check-in" if anomaly else "on-track",
            "pattern": note,
            "explanation": explain_score(signals, chance, session.destination),
            "route_ready": signals["route_ready"],
            "signals": {
                "route_deviation_miles": round(signals["route_deviation_miles"], 3),
                "stop_minutes": round(signals["stop_minutes"], 2),
                "eta_slip_minutes": round(signals["eta_slip_minutes"], 2),
                "movement_mph": round(signals["movement_mph"], 2),
            },
        }
    )


@login_required
@require_http_methods(["GET"])
def session_export(request, session_id):
    session = _owned_session(session_id, request.user)
    payload = {
        "trip_type": session.trip_type,
        "destination": session.destination,
        "monitoring": session.monitoring,
        "status": session.status,
        "escalated": session.escalated,
        "marked_safe": session.marked_safe,
        "checkins": [
            {
                "number": item.number,
                "answered": item.answered,
                "opened_at": item.opened_at.isoformat(),
            }
            for item in session.checkins.order_by("number")
        ],
        "pings": [
            {
                "contact": item.contact.name,
                "shared_location": item.shared_location,
                "sent_alert": item.sent_alert,
                "message": item.message,
                "created_at": item.created_at.isoformat(),
            }
            for item in session.pings.select_related("contact")
        ],
        "scores": [
            {
                "probability": item.probability,
                "threshold": item.threshold,
                "decision": item.decision,
                "pattern": item.pattern_note,
                "model": item.model_name,
                "created_at": item.created_at.isoformat(),
            }
            for item in session.scores.all()
        ],
        "location_updates": session.fixes.count(),
    }
    response = JsonResponse(payload)
    response["Content-Disposition"] = f'attachment; filename="byway-trip-{session.id}.json"'
    return response


def _remember_demo_checkin(request, checkin):
    stored = request.session.get(DEMO_CHECKIN_KEY, [])
    if not isinstance(stored, list):
        stored = []
    if checkin.id not in stored:
        stored.append(checkin.id)
    request.session[DEMO_CHECKIN_KEY] = stored[-20:]
    request.session.modified = True


def _is_demo_checkin(request, checkin):
    stored = request.session.get(DEMO_CHECKIN_KEY, [])
    return bool(checkin and isinstance(stored, list) and checkin.id in stored)


@login_required
@require_http_methods(["POST"])
def session_demo_checkin(request, session_id):
    session = _session_or_404(session_id, request.user)
    if not session.escalated and not session.marked_safe and not session.open_checkin():
        checkin = _open_checkin(session)
        if checkin:
            _remember_demo_checkin(request, checkin)
    return redirect("session_live", session.id)


@login_required
@require_http_methods(["POST"])
def session_answer(request, session_id):
    session = _session_or_404(session_id, request.user)
    nxt = request.POST.get("next", "")
    if nxt == "places" and session.safe_trip:
        return redirect("session_live", session.id)
    choice = request.POST.get("response", "") or nxt
    if choice not in {"okay", "monitor", "places", "unsafe"}:
        choice = "okay"
    checkin = session.open_checkin()
    if checkin:
        checkin.answered = True
        checkin.answered_at = timezone.now()
        checkin.response = choice
        checkin.save()
        session.missed_checkins = 0
        session.save(update_fields=["missed_checkins"])
    if choice == "places":
        return redirect(f"{reverse('safe_nearby')}?return_session={session.id}")
    if choice == "unsafe":
        _begin_unsafe(session)
        return redirect(f"{reverse('session_mode', args=['unsafe'])}?return_session={session.id}")
    return redirect("session_live", session.id)


@login_required
@require_http_methods(["POST"])
def session_miss(request, session_id):
    session = _session_or_404(session_id, request.user)
    checkin = session.open_checkin()
    was_demo = _is_demo_checkin(request, checkin)
    if checkin and timezone.now() + timedelta(seconds=2) >= checkin.deadline:
        _miss_checkin(session, checkin)
    elif checkin is None:
        _refresh_checkins(session)
    opened = session.open_checkin()
    if was_demo and opened:
        _remember_demo_checkin(request, opened)
    session.refresh_from_db()
    if session.unsafe_active:
        return redirect(f"{reverse('session_mode', args=['unsafe'])}?return_session={session.id}")
    target = redirect("session_live", session.id)
    if session.open_checkin():
        target["Location"] += "?notify=1"
    return target


@login_required
@require_http_methods(["POST"])
def session_location(request, session_id):
    session = _session_or_404(session_id, request.user)
    try:
        latitude = float(request.POST.get("latitude", ""))
        longitude = float(request.POST.get("longitude", ""))
        accuracy = request.POST.get("accuracy", "")
        accuracy_meters = float(accuracy) if accuracy else None
    except ValueError:
        return JsonResponse({"ok": False, "error": "Location must be a number."}, status=400)
    if accuracy_meters is not None and accuracy_meters > 100:
        return JsonResponse({"ok": True, "ignored": True})
    session.latitude = latitude
    session.longitude = longitude
    session.save(update_fields=["latitude", "longitude"])
    if session.trip_type == "unsafe":
        LocationFix.objects.create(
            session=session,
            latitude=latitude,
            longitude=longitude,
            accuracy_meters=accuracy_meters,
        )
        return JsonResponse({"ok": True, "ignored": False, "checkin": False, "route_ready": False})
    _refresh_shared_location(session)
    LocationFix.objects.create(
        session=session,
        latitude=latitude,
        longitude=longitude,
        accuracy_meters=accuracy_meters,
    )
    ensure_route(session, latitude, longitude)
    session.refresh_from_db()
    opened = False
    signals = _trip_signals(session)
    if signals and not session.escalated and not session.marked_safe and not session.open_checkin():
        latest = session.scores.first()
        due = latest is None or timezone.now() - latest.created_at >= timedelta(seconds=20)
        if due:
            try:
                _chance, opened = _save_score(session, signals)
            except ValueError:
                opened = False
    latest = session.scores.first()
    payload = {
        "ok": True,
        "ignored": False,
        "route": stored_route(session),
        "steps": stored_steps(session),
        "summary": route_summary(session),
        "checkin": opened,
        "route_ready": bool(session.route_points),
    }
    if latest is not None:
        payload["score"] = {
            "probability": round(latest.probability, 2),
            "deviation_miles": round(latest.route_deviation_miles, 2),
            "stop_minutes": round(latest.stop_minutes),
            "eta_slip_minutes": round(latest.eta_slip_minutes),
            "decision": "check-in" if latest.anomaly else "on-track",
            "pattern": latest.pattern_note,
        }
    return JsonResponse(payload)


@login_required
@require_http_methods(["POST"])
def session_safe(request, session_id):
    session = _session_or_404(session_id, request.user)
    if session.escalated:
        _mark_safe(session)
    return redirect("session_live", session.id)


@login_required
@require_http_methods(["POST"])
def session_summary(request, session_id):
    session = _owned_session(session_id, request.user)
    fetched = request.headers.get("x-requested-with") == "fetch"
    text = _store_summary(session, request.user)
    if fetched:
        return JsonResponse({"ok": True, "summary": text})
    return redirect(f"{reverse('session_live', args=[session.id])}?summary=1")


@login_required
@require_http_methods(["POST"])
def session_end(request, session_id):
    session = _session_or_404(session_id, request.user)
    session.status = "ended"
    session.recording = False
    session.unsafe_active = False
    session.save(update_fields=["status", "recording", "unsafe_active"])
    _store_summary(session, request.user)
    return redirect(f"{reverse('session_live', args=[session.id])}?summary=1")


@login_required
@require_http_methods(["POST"])
def session_unsafe_end(request, session_id):
    session = _session_or_404(session_id, request.user)
    standalone = session.trip_type == "unsafe"
    session.recording = False
    session.unsafe_active = False
    fields = ["recording", "unsafe_active"]
    if standalone:
        session.status = "ended"
        fields.append("status")
    session.save(update_fields=fields)
    _store_summary(session, request.user)
    if standalone:
        return redirect("trips")
    return redirect("session_live", session.id)


@login_required
@require_http_methods(["POST"])
def session_recording(request, session_id):
    session = _session_or_404(session_id, request.user)
    if not session.recording:
        return JsonResponse({"ok": False}, status=409)
    upload = request.FILES.get("audio")
    if upload is None or upload.size == 0 or upload.size > 2_000_000:
        return JsonResponse({"ok": False, "error": "That recording could not be saved."}, status=400)
    folder = Path(settings.BASE_DIR) / "recordings" / str(session.id)
    folder.mkdir(parents=True, exist_ok=True)
    stored_name = f"{session.id}/{timezone.now().strftime('%H%M%S%f')}.webm"
    path = Path(settings.BASE_DIR) / "recordings" / stored_name
    with path.open("wb") as handle:
        for chunk in upload.chunks():
            handle.write(chunk)
    TripAudio.objects.create(session=session, stored_name=stored_name)
    return JsonResponse({"ok": True})


@login_required
@require_http_methods(["GET"])
def session_audio(request, session_id, audio_id):
    session = _owned_session(session_id, request.user)
    clip = get_object_or_404(TripAudio, pk=audio_id, session=session)
    path = Path(settings.BASE_DIR) / "recordings" / clip.stored_name
    if not path.is_file():
        raise Http404
    return FileResponse(path.open("rb"), content_type="audio/webm")


@login_required
@require_http_methods(["GET"])
def unsafe_begin(request):
    existing = (
        SafetySession.objects.filter(
            user=request.user,
            trip_type="unsafe",
            status="active",
            unsafe_active=True,
        )
        .order_by("-id")
        .first()
    )
    if existing is None:
        existing = SafetySession.objects.create(
            user=request.user,
            trip_type="unsafe",
            destination="Unsafe Mode",
            monitoring=UserProfile.load(request.user).monitoring,
            status="active",
            recording=True,
            unsafe_active=True,
            recording_started_at=timezone.now(),
        )
    return redirect(f"{reverse('session_mode', args=['unsafe'])}?return_session={existing.id}")


def _invited(request):
    stored = request.session.get(GROUP_INVITE_KEY, [])
    if not isinstance(stored, list):
        return []
    people = []
    for item in stored:
        if isinstance(item, str) and item.strip():
            people.append({"name": item.strip(), "phone": "", "contact_id": None})
        elif isinstance(item, dict):
            name = item.get("name")
            phone = item.get("phone") if isinstance(item.get("phone"), str) else ""
            contact_id = item.get("contact_id")
            if isinstance(name, str) and name.strip():
                people.append(
                    {
                        "name": name.strip(),
                        "phone": phone.strip(),
                        "contact_id": contact_id if isinstance(contact_id, int) else None,
                    }
                )
    return people


def _invited_names(request):
    return [person["name"] for person in _invited(request)]


def _group_people(user, invited):
    people = []
    for contact in Contact.objects.filter(user=user).order_by("name", "id"):
        matched = any(
            item["contact_id"] == contact.id
            or (item["contact_id"] is None and item["name"].casefold() == contact.name.casefold())
            for item in invited
        )
        people.append(
            {
                "id": contact.id,
                "name": contact.name,
                "detail": contact.phone,
                "avatar": "",
                "invited": matched,
                "initial": contact.name[:1].upper(),
            }
        )
    return people


def _added_people(user, invited):
    contact_ids = set(Contact.objects.filter(user=user).values_list("id", flat=True))
    contact_names = {name.casefold() for name in Contact.objects.filter(user=user).values_list("name", flat=True)}
    added = []
    for person in invited:
        if person["contact_id"] in contact_ids:
            continue
        if person["contact_id"] is None and person["name"].casefold() in contact_names:
            continue
        added.append(
            {
                "name": person["name"],
                "detail": person["phone"],
                "initial": person["name"][:1].upper(),
            }
        )
    return added


def _group_assignment(invited):
    """Place the host, then each invited person, at the next ready spot."""
    roster = [{"name": "You", "initial": "Y"}]
    for person in invited:
        roster.append({"name": person["name"], "initial": person["name"][:1].upper()})
    colors = ("#1b5e52", "#3d5a80", "#8a6a4f")
    directions = ("top", "right", "left")
    offsets = ([0, -10], [12, 0], [-12, 0])
    members = []
    pins = []
    for index, person in enumerate(roster):
        spot = GROUP_SPOTS[index % len(GROUP_SPOTS)]
        members.append(
            {
                "name": person["name"],
                "detail": spot["name"],
                "avatar": "",
                "initial": person["initial"],
                "status": "",
            }
        )
        pins.append(
            {
                "name": person["name"],
                "latitude": spot["latitude"],
                "longitude": spot["longitude"],
                "color": colors[index % len(colors)],
                "direction": directions[index % len(directions)],
                "offset": offsets[index % len(offsets)],
            }
        )
    return members, pins


def _joined_names(names):
    if len(names) == 1:
        return names[0]
    if len(names) == 2:
        return f"{names[0]} and {names[1]}"
    return f"{', '.join(names[:-1])}, and {names[-1]}"


def _group_messages(request):
    stored = request.session.get(GROUP_MESSAGE_KEY, [])
    if not isinstance(stored, list):
        return []
    notes = []
    for item in stored:
        if not isinstance(item, dict):
            continue
        text = item.get("text")
        names = item.get("names")
        stamp = item.get("at")
        if not isinstance(text, str) or not text.strip():
            continue
        if not isinstance(names, list):
            continue
        clean = [name.strip() for name in names if isinstance(name, str) and name.strip()]
        if not clean:
            continue
        notes.append(
            {
                "text": text.strip(),
                "who": _joined_names(clean),
                "at": stamp if isinstance(stamp, str) else "",
            }
        )
    return notes


def _remember_invite(request, name, phone, contact_id=None):
    invited = _invited(request)
    keys = {item["name"].casefold() for item in invited}
    if contact_id is not None and any(item["contact_id"] == contact_id for item in invited):
        return invited
    if name.casefold() in keys:
        return invited
    invited.append({"name": name, "phone": phone, "contact_id": contact_id})
    request.session[GROUP_INVITE_KEY] = invited
    request.session.modified = True
    return invited


def _outing_ready(request):
    return bool(_invited(request))


@login_required
@require_http_methods(["GET", "POST"])
def group_invite(request):
    error = ""
    notice = ""
    if request.method == "POST":
        contact_raw = (request.POST.get("contact_id") or "").strip()
        posted_name = "name" in request.POST or "phone" in request.POST
        saved = False
        if contact_raw:
            if not contact_raw.isdigit():
                error = "That contact is not on your list."
            else:
                contact = Contact.objects.filter(user=request.user, id=int(contact_raw)).first()
                if contact is None:
                    error = "That contact is not on your list."
                else:
                    _remember_invite(request, contact.name, contact.phone, contact.id)
                    saved = True
                    notice = "invite"
        elif posted_name:
            name = request.POST.get("name", "").strip()
            phone = request.POST.get("phone", "").strip()
            digits = "".join(character for character in phone if character.isdigit())
            if not name or not phone:
                error = "Add a name and a phone number."
            elif any(character.isdigit() for character in name) or not (2 <= len(name) <= 80):
                error = "Use a name in the name field."
            elif len(phone) > 32 or len(digits) < 7:
                error = "Enter a phone number with at least 7 digits."
            else:
                _remember_invite(request, name, phone)
                saved = True
                notice = "invite"
        if saved and not error:
            request.session["group_notice"] = notice
            return redirect("group_invite")
    else:
        notice = request.session.pop("group_notice", "")
        request.session.pop(GROUP_PLACE_KEY, None)
    invited = _invited(request)
    people = _group_people(request.user, invited)
    return render(
        request,
        "trips/session_group_invite.html",
        {
            "people": people,
            "added": _added_people(request.user, invited),
            "error": error,
            "notice": notice,
            "ready": _outing_ready(request),
            "hold": "Invite someone to open the outing. It starts only for the people you invite.",
        },
    )


@login_required
@require_http_methods(["GET"])
def session_mode(request, mode):
    try:
        template, title = MODES[mode]
    except KeyError as error:
        raise Http404 from error
    if mode == "group" and not _outing_ready(request):
        return redirect("group_invite")
    context = preview_context(request, mode)
    context["page_title"] = title
    if mode == "group":
        members, pins = _group_assignment(_invited(request))
        context["group_members"] = members
        context["group_pins"] = pins
        context["group_place"] = "Group outing"
        count = len(members)
        context["group_count"] = "1 member" if count == 1 else f"{count} members"
        context["group_messages"] = _group_messages(request)
        context["group_message_error"] = request.session.pop("group_message_error", "")
    if mode == "unsafe":
        recording_session = _unsafe_target(request)
        if recording_session is not None:
            _begin_unsafe(recording_session)
            names = [
                member.contact.name
                for member in recording_session.members.select_related("contact").order_by("contact_id")
            ]
            context["share_with"] = ", ".join(names)
            context["recording_session"] = recording_session
            context["summary_enabled"] = True
    return render(request, template, context)


def _unsafe_target(request):
    raw = request.GET.get("return_session", "")
    if not raw.isdigit():
        return None
    session = SafetySession.objects.filter(
        pk=int(raw),
        user=request.user,
        status="active",
    ).first()
    if session is None:
        return None
    if session.trip_type == "unsafe" or session.unsafe_active:
        return session
    return None


@login_required
@require_http_methods(["POST"])
def group_message(request):
    invited = _invited_names(request)
    if not invited:
        return redirect("group_invite")
    text = request.POST.get("message", "").strip()
    if not text:
        request.session["group_message_error"] = "Write a message first."
        return redirect("session_mode", mode="group")
    if len(text) > 280:
        request.session["group_message_error"] = "Keep the message under 280 characters."
        return redirect("session_mode", mode="group")
    stored = request.session.get(GROUP_MESSAGE_KEY, [])
    if not isinstance(stored, list):
        stored = []
    stamp = timezone.localtime().strftime("%I:%M %p").lstrip("0")
    stored.append({"text": text, "names": list(invited), "at": stamp})
    request.session[GROUP_MESSAGE_KEY] = stored[-20:]
    request.session.modified = True
    return redirect("session_mode", mode="group")


@login_required
@require_http_methods(["POST"])
def group_end(request):
    request.session.pop(GROUP_INVITE_KEY, None)
    request.session.pop(GROUP_MESSAGE_KEY, None)
    request.session.pop(GROUP_PLACE_KEY, None)
    request.session.pop("group_invite_saved", None)
    request.session.pop("group_notice", None)
    request.session.pop("group_message_error", None)
    request.session.modified = True
    return redirect("home")


@login_required
@require_http_methods(["GET", "POST"])
def contacts(request):
    error = ""
    name = ""
    phone = ""
    if request.method == "POST":
        name = request.POST.get("name", "").strip()
        phone = request.POST.get("phone", "").strip()
        digits = "".join(character for character in phone if character.isdigit())
        if not name or not phone:
            error = "Add a name and a phone number."
        elif len(name) > 80 or len(phone) > 32:
            error = "Use a shorter name or phone number."
        elif len(digits) < 7:
            error = "Enter a phone number with at least 7 digits."
        elif Contact.objects.filter(user=request.user, name__iexact=name, phone=phone).exists():
            error = "That contact is already saved."
        else:
            Contact.objects.create(user=request.user, name=name, phone=phone)
            return redirect("contacts")
    return render(
        request,
        "trips/contacts.html",
        {
            "contacts": Contact.objects.filter(user=request.user),
            "preferred_id": getattr(_preferred_contact(request.user), "id", None),
            "error": error,
            "draft_name": name if error else "",
            "draft_phone": phone if error else "",
        },
    )


@login_required
@require_http_methods(["POST"])
def contact_delete(request, contact_id):
    get_object_or_404(Contact, pk=contact_id, user=request.user).delete()
    return redirect("contacts")


@login_required
@require_http_methods(["GET"])
def trip_list(request):
    sessions = SafetySession.objects.filter(user=request.user).exclude(trip_type="unsafe")
    trip_filter = request.GET.get("status", "all")
    if trip_filter == "active":
        visible = sessions.filter(status="active", escalated=False)
    elif trip_filter == "pinged":
        visible = sessions.filter(escalated=True)
    else:
        trip_filter = "all"
        visible = sessions
    unsafe = SafetySession.objects.filter(user=request.user, trip_type="unsafe")
    if trip_filter == "active":
        unsafe = unsafe.filter(status="active")
    elif trip_filter == "pinged":
        unsafe = unsafe.none()
    return render(
        request,
        "trips/trips.html",
        {
            "sessions": list(visible.order_by("-id")[:20]),
            "trip_filter": trip_filter,
            "trip_total": sessions.count(),
            "trip_pinged": sessions.filter(escalated=True).count(),
            "unsafe_rows": list(unsafe.order_by("-created_at")[:8]),
        },
    )


@login_required
@require_http_methods(["GET"])
def unsafe_record(request, session_id):
    session = _owned_session(session_id, request.user)
    if session.trip_type != "unsafe":
        return redirect("session_live", session.id)
    if session.status == "active" and session.unsafe_active:
        return redirect(f"{reverse('session_mode', args=['unsafe'])}?return_session={session.id}")
    points = [[fix.latitude, fix.longitude] for fix in session.fixes.all()]
    return render(
        request,
        "trips/unsafe_record.html",
        {
            "session": session,
            "points": points,
            "clips": session.recordings.all(),
            "page_title": "Unsafe Mode",
        },
    )


def _apply_rules(target, rules):
    target.checkin = "checkin" in rules
    target.share_location = "location" in rules
    target.send_alert = "alert" in rules


@login_required
@require_http_methods(["GET", "POST"])
def escalation(request):
    settings = EscalationSettings.load(request.user)
    if request.method == "POST":
        _apply_rules(settings, request.POST.getlist("rule"))
        settings.save()
        return redirect("/contacts/escalation/?saved=1")
    return render(
        request,
        "trips/escalation.html",
        {
            "contacts": Contact.objects.filter(user=request.user),
            "selected_rules": settings.selected_rules(),
            "saved": request.GET.get("saved") == "1",
        },
    )


@login_required
@require_http_methods(["GET", "POST"])
def contact_edit(request, contact_id):
    contact = get_object_or_404(Contact, pk=contact_id, user=request.user)
    settings = EscalationSettings.load(request.user)
    if request.method == "POST":
        contact.custom_rules = request.POST.get("mode") == "custom"
        if contact.custom_rules:
            _apply_rules(contact, request.POST.getlist("rule"))
        contact.save()
        return redirect(f"/contacts/{contact.id}/edit/?saved=1")
    if contact.custom_rules:
        selected = contact.selected_rules()
    else:
        selected = settings.selected_rules()
    return render(
        request,
        "trips/contact_edit.html",
        {
            "contact": contact,
            "selected_rules": selected,
            "saved": request.GET.get("saved") == "1",
        },
    )


@login_required
@require_http_methods(["GET"])
def model_lab(request):
    ran = request.GET.get("run") == "1"
    return render(
        request,
        "trips/model_lab.html",
        {
            "ran": ran,
            "cases": lab_rows() if ran else [],
            "model_name": MODEL_NAME,
        },
    )
