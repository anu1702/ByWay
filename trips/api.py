"""JSON API for the React Native app. The website views stay the course app."""

import json
import time
from datetime import timedelta

from django.contrib.auth import authenticate
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from accounts.models import UserProfile
from accounts.services import demo_user
from accounts.tokens import issue_token, user_from_bearer
from trips.models import Contact, LocationFix, SafetySession, SessionContact
from trips.routing import ensure_destination, ensure_route, route_summary, search_places, stored_route, stored_steps
from trips.safe_places import nearby_open_places
from trips.views import (
    GROUP_SPOTS,
    MONITOR_NOTES,
    TRIP_CHOICES,
    TRIP_LABELS,
    _group_assignment,
    _preferred_contact,
    _refresh_checkins,
    _refresh_shared_location,
    _save_score,
    _session_or_404,
    _start_location_share,
    _store_summary,
    _trip_signals,
)

_LIMITS = {}


def _json(request):
    content_type = request.content_type or ""
    if "json" in content_type:
        try:
            data = json.loads(request.body.decode() or "{}")
        except json.JSONDecodeError:
            return None
        return data if isinstance(data, dict) else None
    return request.POST


def _limited(key, seconds):
    now = time.time()
    last = _LIMITS.get(key)
    if last is not None and now - last < seconds:
        return True
    _LIMITS[key] = now
    return False


def _auth(view):
    @csrf_exempt
    def wrapped(request, *args, **kwargs):
        user = user_from_bearer(request)
        if user is None:
            return JsonResponse({"error": "Sign in again."}, status=401)
        request.user = user
        return view(request, *args, **kwargs)

    wrapped.__name__ = view.__name__
    return wrapped


def _account(user, token):
    profile = UserProfile.load(user)
    active = SafetySession.objects.filter(user=user, status="active").first()
    return {
        "token": token,
        "username": user.username,
        "name": user.first_name or user.username,
        "monitoring": profile.monitoring,
        "active_session": active.id if active else None,
    }


def _contact_row(contact, preferred_id):
    return {
        "id": contact.id,
        "name": contact.name,
        "phone": contact.phone,
        "preferred": contact.id == preferred_id,
        "custom_rules": contact.custom_rules,
        "rules": contact.selected_rules(),
    }


def _contact_list(user):
    preferred = _preferred_contact(user)
    preferred_id = preferred.id if preferred else None
    rows = [
        _contact_row(contact, preferred_id)
        for contact in Contact.objects.filter(user=user)
    ]
    return JsonResponse({"contacts": rows})


def _checkin_row(session):
    checkin = session.open_checkin()
    if checkin is None:
        return None
    choices = [
        {"id": "ok", "label": "I'm Okay"},
        {"id": "monitor", "label": "Keep Monitoring"},
    ]
    if not session.safe_trip:
        choices.append({"id": "places", "label": "Get Me Out"})
    choices.append({"id": "unsafe", "label": "Activate Unsafe Mode"})
    return {
        "id": checkin.id,
        "deadline": checkin.deadline.isoformat(),
        "choices": choices,
    }


def _score_row(session):
    latest = session.scores.first()
    if latest is None:
        return None
    return {
        "probability": round(latest.probability, 2),
        "decision": "check-in" if latest.anomaly else "on-track",
        "deviation_miles": round(latest.route_deviation_miles, 2),
        "stop_minutes": round(latest.stop_minutes),
        "pattern": latest.pattern_note,
        "explanation": latest.explanation,
    }


def _share_names(session):
    return list(
        session.pings.filter(shared_location=True, sent_alert=False)
        .select_related("contact")
        .order_by("id")
        .values_list("contact__name", flat=True)
    )


def _session_row(session):
    if session.status == "active" and session.trip_type != "unsafe":
        _refresh_checkins(session)
        session.refresh_from_db()
        if session.destination_latitude is None:
            ensure_destination(session)
            session.refresh_from_db()
    return {
        "id": session.id,
        "destination": session.destination,
        "trip_type": session.trip_type,
        "trip_label": "Unsafe Mode" if session.trip_type == "unsafe" else TRIP_LABELS.get(session.trip_type, "Walk"),
        "monitoring": session.monitoring,
        "status": session.status,
        "safe_trip": session.safe_trip,
        "unsafe_active": session.unsafe_active,
        "recording": session.recording,
        "recording_started_at": session.recording_started_at.isoformat() if session.recording_started_at else None,
        "latitude": session.latitude,
        "longitude": session.longitude,
        "destination_latitude": session.destination_latitude,
        "destination_longitude": session.destination_longitude,
        "checkin": _checkin_row(session),
        "score": _score_row(session),
        "share_names": _share_names(session),
        "route": stored_route(session),
        "path": [[fix.latitude, fix.longitude] for fix in session.fixes.all()[:400]],
        "steps": stored_steps(session),
        "summary": route_summary(session),
        "ai_summary": session.ai_summary,
    }


@csrf_exempt
@require_http_methods(["POST"])
def api_login(request):
    data = _json(request)
    if data is None:
        return JsonResponse({"error": "Send a JSON sign-in."}, status=400)
    if data.get("demo") in {True, "1", 1}:
        user = demo_user()
    else:
        username = str(data.get("username") or "").strip()
        password = str(data.get("password") or "")
        user = authenticate(request, username=username, password=password)
        if user is None:
            return JsonResponse({"error": "That username and password did not match."}, status=400)
    return JsonResponse(_account(user, issue_token(user)))


@csrf_exempt
@require_http_methods(["POST"])
def api_register(request):
    data = _json(request)
    if data is None:
        return JsonResponse({"error": "Send a JSON registration."}, status=400)
    username = str(data.get("username") or "").strip()
    password = str(data.get("password") or "")
    if not username or not password:
        return JsonResponse({"error": "Choose a username and a password."}, status=400)
    if User.objects.filter(username__iexact=username).exists():
        return JsonResponse({"error": "That username is already in use."}, status=400)
    try:
        validate_password(password, User(username=username))
    except ValidationError as exc:
        return JsonResponse({"error": " ".join(exc.messages)}, status=400)
    user = User.objects.create_user(username=username, password=password)
    UserProfile.load(user)
    return JsonResponse(_account(user, issue_token(user)))


@_auth
@require_http_methods(["GET"])
def api_me(request):
    return JsonResponse(_account(request.user, issue_token(request.user)))


def _clean_contact(data, contact=None):
    name = str(data.get("name") if "name" in data else (contact.name if contact else "")).strip()
    phone = str(data.get("phone") if "phone" in data else (contact.phone if contact else "")).strip()
    digits = "".join(character for character in phone if character.isdigit())
    if not name or not phone:
        return None, JsonResponse({"error": "Add a name and a phone number."}, status=400)
    if len(name) > 80 or len(phone) > 32 or len(digits) < 7:
        return None, JsonResponse({"error": "Check the name and phone number."}, status=400)
    return (name, phone), None


@_auth
@require_http_methods(["GET", "POST"])
def api_contacts(request):
    if request.method == "POST":
        data = _json(request) or {}
        cleaned, error = _clean_contact(data)
        if error:
            return error
        name, phone = cleaned
        if Contact.objects.filter(user=request.user, name__iexact=name, phone=phone).exists():
            return JsonResponse({"error": "That contact is already saved."}, status=400)
        Contact.objects.create(user=request.user, name=name, phone=phone)
    return _contact_list(request.user)


@_auth
@require_http_methods(["POST"])
def api_contact_detail(request, contact_id):
    contact = Contact.objects.filter(user=request.user, pk=contact_id).first()
    if contact is None:
        return JsonResponse({"error": "That contact is not on your list."}, status=404)
    data = _json(request) or {}
    if data.get("delete"):
        contact.delete()
        return _contact_list(request.user)
    cleaned, error = _clean_contact(data, contact)
    if error:
        return error
    name, phone = cleaned
    duplicate = Contact.objects.filter(user=request.user, name__iexact=name, phone=phone).exclude(pk=contact.id)
    if duplicate.exists():
        return JsonResponse({"error": "That contact is already saved."}, status=400)
    contact.name = name
    contact.phone = phone
    if "custom_rules" in data:
        contact.custom_rules = data.get("custom_rules") in {True, "1", 1}
    if contact.custom_rules:
        rules = data.get("rules") if isinstance(data.get("rules"), list) else []
        contact.checkin = "checkin" in rules
        contact.share_location = "location" in rules
        contact.send_alert = "alert" in rules
    contact.save()
    return _contact_list(request.user)


@_auth
@require_http_methods(["POST"])
def api_place_search(request):
    data = _json(request) or {}
    query = str(data.get("query") or "").strip()[:120]
    if len(query) < 2:
        return JsonResponse({"places": [], "error": "Type at least two letters."})
    if _limited(f"place:{request.user.id}", 1.1):
        return JsonResponse({"places": [], "error": "Wait a moment, then search again."}, status=429)
    places = search_places(query)
    if places is None:
        return JsonResponse(
            {"places": [], "error": "The map search is unavailable. You can still start with the name you typed."}
        )
    return JsonResponse({"places": places})


@_auth
@require_http_methods(["POST"])
def api_safe_search(request):
    data = _json(request) or {}
    try:
        latitude = float(data.get("latitude"))
        longitude = float(data.get("longitude"))
        accuracy = data.get("accuracy")
        accuracy_meters = float(accuracy) if accuracy not in {None, ""} else None
    except (TypeError, ValueError):
        return JsonResponse({"places": [], "error": "Location must be a number."}, status=400)
    if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
        return JsonResponse({"places": [], "error": "That location is not usable."}, status=400)
    if accuracy_meters is not None and accuracy_meters > 1500:
        return JsonResponse(
            {"places": [], "error": "That location is too uncertain. Step outside or nearer a window and try again."}
        )
    if _limited(f"safe:{request.user.id}", 2):
        return JsonResponse({"places": [], "error": "Wait a moment, then search again."}, status=429)
    found = nearby_open_places(latitude, longitude, timezone.localtime())
    if not found["places"] and found["fallback"]:
        return JsonResponse(
            {"places": [], "fallback": True, "error": "The place search is unavailable. Try again in a moment."}
        )
    return JsonResponse(
        {
            "places": found["places"],
            "fallback": found["fallback"],
            "approximate": accuracy_meters is not None and accuracy_meters > 100,
        }
    )


def _place_point(data, destination):
    label = str(data.get("place_label") or "").strip()[:120]
    if not label or label != destination:
        return None
    try:
        latitude = float(data.get("place_latitude"))
        longitude = float(data.get("place_longitude"))
    except (TypeError, ValueError):
        return None
    if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
        return None
    return latitude, longitude


@_auth
@require_http_methods(["POST"])
def api_session_begin(request):
    data = _json(request)
    if data is None:
        return JsonResponse({"error": "Send the trip as JSON."}, status=400)
    trip = str(data.get("trip_type") or "walk")
    if trip not in TRIP_CHOICES:
        trip = "walk"
    safe_trip = data.get("safe_trip") in {True, "1", 1}
    if safe_trip:
        monitoring = "cautious"
    else:
        monitoring = str(data.get("monitoring") or "balanced")
        if monitoring not in MONITOR_NOTES:
            monitoring = "balanced"
    destination = str(data.get("destination") or "").strip()[:120]
    if not destination:
        return JsonResponse({"error": "Add a destination."}, status=400)
    chosen = _place_point(data, destination)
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
    raw_share = data.get("share_with") or []
    if not isinstance(raw_share, list):
        raw_share = [raw_share]
    for value in raw_share:
        if str(value).isdigit():
            selected.append(int(value))
    if safe_trip:
        preferred = _preferred_contact(request.user)
        if preferred is not None and preferred.id not in selected:
            selected.append(preferred.id)
    for contact in Contact.objects.filter(user=request.user, id__in=selected):
        SessionContact.objects.create(session=session, contact=contact)
    if safe_trip:
        _start_location_share(session)
    return JsonResponse(_session_row(session))


@_auth
@require_http_methods(["GET"])
def api_session(request, session_id):
    session = _session_or_404(session_id, request.user) if request.GET.get("active") == "1" else None
    if session is None:
        from django.shortcuts import get_object_or_404

        session = get_object_or_404(SafetySession, pk=session_id, user=request.user)
    return JsonResponse(_session_row(session))


@_auth
@require_http_methods(["POST"])
def api_session_location(request, session_id):
    session = SafetySession.objects.filter(pk=session_id, user=request.user).first()
    if session is None:
        return JsonResponse({"error": "That trip was not found."}, status=404)
    data = _json(request) or {}
    try:
        latitude = float(data.get("latitude"))
        longitude = float(data.get("longitude"))
        accuracy = data.get("accuracy")
        accuracy_meters = float(accuracy) if accuracy not in {None, ""} else None
    except (TypeError, ValueError):
        return JsonResponse({"ok": False, "error": "Location must be a number."}, status=400)
    if session.status != "active":
        payload = _session_row(session)
        payload["ok"] = True
        payload["ignored"] = True
        return JsonResponse(payload)
    if accuracy_meters is not None and accuracy_meters > 100:
        return JsonResponse({"ok": True, "ignored": True, "session": _session_row(session)})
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
        payload = _session_row(session)
        payload["ok"] = True
        payload["ignored"] = False
        payload["checkin_opened"] = False
        return JsonResponse(payload)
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
    payload = _session_row(session)
    payload["ok"] = True
    payload["ignored"] = False
    payload["checkin_opened"] = opened
    return JsonResponse(payload)


@_auth
@require_http_methods(["POST"])
def api_session_answer(request, session_id):
    session = _session_or_404(session_id, request.user)
    data = _json(request) or {}
    choice = str(data.get("choice") or "")
    if choice == "places" and session.safe_trip:
        return JsonResponse(_session_row(session))
    checkin = session.open_checkin()
    if checkin and choice in {"ok", "monitor", "places", "unsafe"}:
        checkin.answered = True
        checkin.answered_at = timezone.now()
        checkin.response = "okay" if choice == "ok" else choice
        checkin.save()
        session.missed_checkins = 0
        session.save(update_fields=["missed_checkins"])
    session.refresh_from_db()
    payload = _session_row(session)
    if choice == "unsafe":
        payload["next"] = "unsafe"
    elif choice == "places":
        payload["next"] = "places"
    return JsonResponse(payload)


@_auth
@require_http_methods(["POST"])
def api_session_end(request, session_id):
    from django.shortcuts import get_object_or_404

    session = get_object_or_404(SafetySession, pk=session_id, user=request.user)
    session.status = "ended"
    session.recording = False
    session.unsafe_active = False
    session.save(update_fields=["status", "recording", "unsafe_active"])
    _store_summary(session, request.user)
    return JsonResponse({"ok": True, "ai_summary": session.ai_summary})


@_auth
@require_http_methods(["POST"])
def api_session_unsafe_end(request, session_id):
    session = _session_or_404(session_id, request.user)
    session.recording = False
    session.unsafe_active = False
    session.save(update_fields=["recording", "unsafe_active"])
    return JsonResponse(_session_row(session))


def _group_key(user):
    return f"byway-mobile-group-{user.id}"


def _group_load(user):
    stored = cache.get(_group_key(user))
    if not isinstance(stored, list):
        return []
    return [item for item in stored if isinstance(item, dict) and item.get("name")]


def _group_save(user, invited):
    cache.set(_group_key(user), invited, 60 * 60 * 8)


def _public_invites(invited):
    return [{"name": item["name"]} for item in invited]


@_auth
@require_http_methods(["GET", "POST"])
def api_group(request):
    invited = _group_load(request.user)
    if request.method == "POST":
        data = _json(request) or {}
        if data.get("clear"):
            cache.delete(_group_key(request.user))
            invited = []
            data = {}
        contact_raw = str(data.get("contact_id") or "").strip()
        if not data:
            contact_raw = ""
        elif contact_raw:
            if not contact_raw.isdigit():
                return JsonResponse({"error": "That contact is not on your list."}, status=400)
            contact = Contact.objects.filter(user=request.user, id=int(contact_raw)).first()
            if contact is None:
                return JsonResponse({"error": "That contact is not on your list."}, status=400)
            if not any(item.get("contact_id") == contact.id for item in invited):
                invited.append({"name": contact.name, "phone": contact.phone, "contact_id": contact.id})
        else:
            name = str(data.get("name") or "").strip()
            phone = str(data.get("phone") or "").strip()
            digits = "".join(character for character in phone if character.isdigit())
            if not name or not phone:
                return JsonResponse({"error": "Add a name and a phone number."}, status=400)
            if any(character.isdigit() for character in name) or not (2 <= len(name) <= 80):
                return JsonResponse({"error": "Use a name in the name field."}, status=400)
            if len(phone) > 32 or len(digits) < 7:
                return JsonResponse({"error": "Enter a phone number with at least 7 digits."}, status=400)
            if name.casefold() not in {item["name"].casefold() for item in invited}:
                invited.append({"name": name, "phone": phone, "contact_id": None})
        _group_save(request.user, invited)
    members, pins = _group_assignment(invited) if invited else ([], [])
    return JsonResponse(
        {
            "invited": _public_invites(invited),
            "ready": bool(invited),
            "members": members,
            "pins": [
                {"name": pin["name"], "place": GROUP_SPOTS[index % len(GROUP_SPOTS)]["name"]}
                for index, pin in enumerate(pins)
            ],
            "note": "Each person is placed at a ready spot. These are not live locations. A phone text is not sent.",
        }
    )


def _trip_state(session):
    if session.marked_safe:
        return "Marked safe"
    if session.escalated:
        return "Contacts pinged"
    if session.status == "active":
        return "Active"
    return "Ended"


def _trip_row(session):
    return {
        "id": session.id,
        "destination": session.destination,
        "trip_type": session.trip_type,
        "trip_label": "Unsafe Mode" if session.trip_type == "unsafe" else TRIP_LABELS.get(session.trip_type, "Walk"),
        "when": timezone.localtime(session.created_at).strftime("%b %-d"),
        "state": "In progress" if session.trip_type == "unsafe" and session.status == "active" else _trip_state(session),
        "unsafe_mode": session.trip_type == "unsafe",
    }


@_auth
@require_http_methods(["GET"])
def api_trips(request):
    status = request.GET.get("status", "all")
    sessions = SafetySession.objects.filter(user=request.user).exclude(trip_type="unsafe")
    unsafe = SafetySession.objects.filter(user=request.user, trip_type="unsafe")
    if status == "active":
        sessions = sessions.filter(status="active", escalated=False)
        unsafe = unsafe.filter(status="active")
    elif status == "pinged":
        sessions = sessions.filter(escalated=True)
        unsafe = unsafe.none()
    else:
        status = "all"
    return JsonResponse(
        {
            "filter": status,
            "total": SafetySession.objects.filter(user=request.user).exclude(trip_type="unsafe").count(),
            "pinged": SafetySession.objects.filter(user=request.user, escalated=True).exclude(trip_type="unsafe").count(),
            "trips": [_trip_row(session) for session in sessions.order_by("-id")[:20]],
            "unsafe": [_trip_row(session) for session in unsafe.order_by("-created_at")[:8]],
        }
    )


@_auth
@require_http_methods(["GET", "POST"])
def api_profile(request):
    profile = UserProfile.load(request.user)
    if request.method == "POST":
        data = _json(request) or {}
        monitoring = str(data.get("monitoring") or profile.monitoring)
        audio = str(data.get("audio") or profile.audio)
        location = str(data.get("location") or profile.location)
        escalation = str(data.get("escalation") or profile.escalation)
        if monitoring in {"cautious", "balanced", "calm"}:
            profile.monitoring = monitoring
        if audio in {"1", "7", "keep"}:
            profile.audio = audio
        if location in {"7", "30", "keep"}:
            profile.location = location
        if escalation in {"contacts", "ask", "off"}:
            profile.escalation = escalation
        profile.save()
    return JsonResponse(
        {
            "name": request.user.first_name or request.user.username,
            "username": request.user.username,
            "monitoring": profile.monitoring,
            "audio": profile.audio,
            "location": profile.location,
            "escalation": profile.escalation,
        }
    )
