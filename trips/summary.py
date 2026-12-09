"""A trip recap for the person who took it. Groq writes it when a key is set."""

import json
import os
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen

from django.conf import settings
from django.utils import timezone

from trips.routing import USER_AGENT, _context

TRIP_LABELS = {
    "walk": "Walk",
    "cycle": "Cycle",
    "transit": "Transit",
    "rideshare": "Rideshare",
}
RESPONSE_TEXT = {
    "okay": "you said you were okay",
    "monitor": "you chose to keep monitoring",
    "places": "you asked to find a place",
    "unsafe": "you activated Unsafe Mode",
    "missed": "you did not answer",
    "open": "it is still open",
}


def trip_summary(session, conversation=""):
    sample = Path(settings.BASE_DIR) / "recordings" / str(session.id) / "sample-summary.txt"
    if sample.is_file():
        text = sample.read_text().strip()
        if text:
            return text[:2000]
    facts = _facts(session)
    if conversation:
        facts["transcript"] = ""
        facts["recording_clips"] = 0
        facts["conversation"] = conversation
    local = _local(facts)
    if facts.get("standalone_unsafe"):
        return local
    key = os.environ.get("BYWAY_GROQ_API_KEY", "").strip()
    if not key:
        return local
    try:
        text = _from_api(facts, key)
    except (URLError, TimeoutError, OSError, ValueError, KeyError, json.JSONDecodeError):
        return local
    text = str(text).replace("\r\n", "\n").strip()
    if not text:
        return local
    return text[:2000]


def _local(facts):
    if facts.get("standalone_unsafe"):
        parts = [f"Unsafe Mode, on its own. Started at {facts['started']}. {facts['state']}"]
        points = facts.get("location_points") or 0
        if points == 1:
            parts.append("Location was saved along the way. 1 point marks the way taken.")
        elif points:
            parts.append(f"Location was saved along the way. {points} points mark the way taken.")
        else:
            parts.append("Location was not available.")
    else:
        parts = [
            (
                f"{facts['trip_label']} to {facts['destination']}. "
                f"{facts['monitoring'].title()} monitoring. Started at {facts['started']}. "
                f"{facts['state']}"
            )
        ]
        if facts["moments"]:
            parts.append("Where it looked unusual: " + " ".join(facts["moments"]))
        elif facts["explanation"]:
            parts.append(facts["explanation"])
        else:
            parts.append("Nothing on this trip crossed the check-in line.")
        if facts["checkins"]:
            parts.append("Check-ins: " + " ".join(facts["checkins"]))
        else:
            parts.append("No check-in opened.")
        if facts["unsafe_reason"]:
            parts.append(facts["unsafe_reason"])
    if facts.get("conversation"):
        parts.append("Sample conversation:\n" + facts["conversation"])
    elif facts["recording_clips"]:
        if facts["transcript"]:
            parts.append("Recording insights: " + facts["transcript"])
        else:
            count = facts["recording_clips"]
            clip = "clip was" if count == 1 else "clips were"
            parts.append(f"Recording: {count} audio {clip} saved. A transcript was not available.")
    else:
        parts.append("No audio was recorded.")
    if facts["marked_safe"]:
        parts.append("You marked this trip safe.")
    elif facts["ping_saved"]:
        parts.append("A ping was saved in Byway. A phone text was not sent.")
    text = "\n\n".join(parts)
    if len(text) <= 2000:
        return text
    return text[:1997].rstrip() + "..."


def _facts(session):
    destination = (session.destination or "your destination").strip() or "your destination"
    started = timezone.localtime(session.created_at).strftime("%I:%M %p").lstrip("0")
    state = "This session has ended." if session.status != "active" else "This trip is still active."
    checkins = []
    chose_unsafe = False
    missed = 0
    for checkin in session.checkins.order_by("id"):
        kind = checkin.response
        if not kind:
            if checkin.answered is True:
                kind = "okay"
            elif checkin.answered is False:
                kind = "missed"
            else:
                kind = "open"
        if kind == "unsafe":
            chose_unsafe = True
        if kind == "missed":
            missed += 1
        when = timezone.localtime(checkin.opened_at).strftime("%I:%M %p").lstrip("0")
        checkins.append(f"Check-in {checkin.number} at {when}: {RESPONSE_TEXT.get(kind, kind)}.")
    moments = []
    latest_explanation = ""
    for score in session.scores.all().order_by("created_at", "id"):
        latest_explanation = score.explanation or latest_explanation
        unusual = (
            score.anomaly
            or score.route_deviation_miles >= 0.35
            or score.stop_minutes >= 8
            or score.eta_slip_minutes >= 10
        )
        if not unusual:
            continue
        when = timezone.localtime(score.created_at).strftime("%I:%M %p").lstrip("0")
        detail = score.explanation or (
            f"The score was {score.probability:.2f}, "
            f"{score.route_deviation_miles:.1f} miles off the route."
        )
        if score.stop_minutes >= 8:
            detail = f"{detail} You had been stopped for about {score.stop_minutes:.0f} minutes."
        if score.eta_slip_minutes >= 10:
            detail = f"{detail} The arrival was about {score.eta_slip_minutes:.0f} minutes behind."
        moments.append(f"At {when}, {detail}")
    if session.unsafe_active and chose_unsafe:
        unsafe_reason = "Unsafe Mode is on because you activated it."
    elif session.unsafe_active and missed >= 2:
        unsafe_reason = "Unsafe Mode is on because two check-ins were missed."
    elif chose_unsafe:
        unsafe_reason = "You activated Unsafe Mode."
    elif session.recording or session.recordings.exists() or missed >= 2:
        unsafe_reason = "Unsafe Mode was used on this trip."
    else:
        unsafe_reason = ""
    clips = list(session.recordings.order_by("-id")[:3])
    script_path = Path(settings.BASE_DIR) / "recordings" / str(session.id) / "sample-conversation.txt"
    conversation = ""
    if script_path.is_file():
        conversation = script_path.read_text().strip()
    raw_transcript = "" if conversation else _transcript(clips)
    transcript = _clear_transcript(raw_transcript)
    recording_note = ""
    if raw_transcript and not transcript:
        recording_note = "A short recording was saved. The words were not clear enough to summarize."
    return {
        "destination": destination,
        "trip_label": TRIP_LABELS.get(session.trip_type, "Trip"),
        "trip_type": session.trip_type,
        "monitoring": session.monitoring,
        "status": session.status,
        "started": started,
        "state": state,
        "explanation": latest_explanation,
        "checkins": checkins,
        "moments": moments[-4:],
        "unusual_on_route": bool(moments),
        "unsafe_reason": unsafe_reason,
        "recording_clips": 0 if conversation else session.recordings.count(),
        "transcript": transcript,
        "recording_note": recording_note,
        "conversation": conversation,
        "marked_safe": bool(session.marked_safe),
        "ping_saved": bool(session.escalated),
        "contact_count": session.members.count(),
        "standalone_unsafe": session.trip_type == "unsafe",
        "location_points": session.fixes.count() if session.trip_type == "unsafe" else 0,
    }


def _clear_transcript(text):
    words = str(text or "").split()
    if len(words) < 8:
        return ""
    if text.rstrip()[-1:] not in ".!?":
        return ""
    return text


def _transcript(clips):
    key = os.environ.get("BYWAY_GROQ_API_KEY", "").strip()
    if not key or not clips:
        return ""
    folder = Path(settings.BASE_DIR) / "recordings"
    lines = []
    deadline = time.monotonic() + 24
    for clip in reversed(clips):
        if time.monotonic() > deadline:
            break
        path = folder / clip.stored_name
        if not path.is_file():
            continue
        try:
            size = path.stat().st_size
        except OSError:
            continue
        if size == 0 or size > 1_500_000:
            continue
        audio = path.read_bytes()
        text = ""
        for _attempt in (1, 2):
            try:
                text = _transcribe(audio, key, path.name)
            except (URLError, TimeoutError, OSError, ValueError, KeyError, json.JSONDecodeError):
                text = ""
                continue
            text = " ".join(str(text).split())
            if text:
                break
        if text:
            lines.append(text)
    return " ".join(lines)[:1200]


def _transcribe(audio, key, filename="clip.webm"):
    base = os.environ.get("BYWAY_GROQ_BASE_URL", "https://api.groq.com/openai/v1").rstrip("/")
    model = os.environ.get("BYWAY_GROQ_WHISPER_MODEL", "whisper-large-v3-turbo")
    suffix = Path(filename).suffix.lower()
    kinds = {".wav": "audio/wav", ".m4a": "audio/mp4", ".mp3": "audio/mpeg", ".webm": "audio/webm"}
    kind = kinds.get(suffix, "audio/webm")
    safe_name = "clip" + (suffix if suffix in kinds else ".webm")
    boundary = "----bywayformboundary"
    body = b"".join(
        [
            f"--{boundary}\r\n".encode(),
            f'Content-Disposition: form-data; name="model"\r\n\r\n{model}\r\n'.encode(),
            f"--{boundary}\r\n".encode(),
            f'Content-Disposition: form-data; name="file"; filename="{safe_name}"\r\n'.encode(),
            f"Content-Type: {kind}\r\n\r\n".encode(),
            audio,
            f"\r\n--{boundary}--\r\n".encode(),
        ]
    )
    request = Request(
        f"{base}/audio/transcriptions",
        data=body,
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "User-Agent": USER_AGENT,
        },
    )
    with urlopen(request, timeout=12, context=_context()) as response:
        data = json.loads(response.read().decode())
    return data.get("text", "")


def _from_api(facts, key):
    base = os.environ.get("BYWAY_GROQ_BASE_URL", "https://api.groq.com/openai/v1").rstrip("/")
    model = os.environ.get("BYWAY_GROQ_MODEL", "qwen/qwen3.8-27b")
    payload = {
        "model": model,
        "temperature": 0.2,
        "max_tokens": 500,
        "messages": [
            {
                "role": "system",
                "content": (
                    "Write a calm summary of this whole trip for the person who took it. "
                    "Use short paragraphs. "
                    "If standalone_unsafe is true, this was Unsafe Mode on its own, with no planned trip. "
                    "Say that location was saved along the way when location_points is greater than zero. "
                    "Do not mention a detour, a long stop, a late arrival, or a check-in. "
                    "Otherwise, say when each check-in opened and how they responded, using only the check-ins in the facts. "
                    "If unusual_on_route is true, say where the trip looked unusual, using only the moments in the facts. "
                    "If unusual_on_route is false and standalone_unsafe is false, say the route did not show a detour, a long stop, or a late arrival. "
                    "Do not say a monitoring level, a safety setting, or Unsafe Mode marked the trip unusual. "
                    "Unsafe Mode is the person's own choice when a check-in says they activated it. Do not call it an alert. "
                    "If a conversation is present, include those lines as a sample dialogue. "
                    "Do not call that dialogue a recording or a transcript. "
                    "If a recording transcript is present and no conversation is present, give one plain sentence of what was said. Do not use quotation marks. "
                    "If recording_note is present, use that sentence and do not say that no words were captured. "
                    "If the transcript is empty and recording_note is empty, say whether audio was recorded and do not invent words. "
                    "Do not say the person is unsafe. Do not tell them to call anyone. "
                    "Do not invent events. Do not call a check-in open unless its response says it is still open. "
                    "Do not say a phone text was sent. "
                    "Do not include phone numbers or map coordinates."
                ),
            },
            {"role": "user", "content": json.dumps(facts)},
        ],
    }
    request = Request(
        f"{base}/chat/completions",
        data=json.dumps(payload).encode(),
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
            "User-Agent": USER_AGENT,
        },
    )
    with urlopen(request, timeout=20, context=_context()) as response:
        data = json.loads(response.read().decode())
    return data["choices"][0]["message"]["content"]
