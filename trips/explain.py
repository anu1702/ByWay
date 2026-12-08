"""One sentence for a check-in. A language-model API is optional. The local sentence is the fallback."""

import json
import os
from urllib.error import URLError
from urllib.request import Request, urlopen

from trips.routing import USER_AGENT, _context


def explain_score(signals, chance, destination):
    local = _local(signals, chance, destination)
    key = os.environ.get("BYWAY_LLM_API_KEY", "").strip()
    if not key:
        return local
    try:
        text = _from_api(signals, chance, destination, key)
    except (URLError, TimeoutError, OSError, ValueError, KeyError, json.JSONDecodeError):
        return local
    text = " ".join(str(text).split())
    if not text:
        return local
    return text[:280]


def _local(signals, chance, destination):
    dest = (destination or "your destination").strip() or "your destination"
    deviation = float(signals["route_deviation_miles"])
    stop = float(signals["stop_minutes"])
    late = float(signals["eta_slip_minutes"])
    score = f"{float(chance):.2f}"
    if deviation >= 0.35:
        reason = f"You are about {deviation:.1f} miles off the route to {dest}."
    elif late >= 10:
        reason = f"The trip to {dest} is about {late:.0f} minutes behind the expected arrival."
    elif stop >= 8:
        reason = f"You have been stopped for about {stop:.0f} minutes on the way to {dest}."
    else:
        reason = f"The trip to {dest} is close to the planned route."
    return f"{reason} The score is {score}. You decide the next step."


def _from_api(signals, chance, destination, key):
    base = os.environ.get("BYWAY_LLM_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    model = os.environ.get("BYWAY_LLM_MODEL", "gpt-4o-mini")
    payload = {
        "model": model,
        "temperature": 0.2,
        "max_tokens": 80,
        "messages": [
            {
                "role": "system",
                "content": (
                    "Write one calm sentence about this trip score. "
                    "Do not say the person is unsafe. Do not tell them to call anyone. "
                    "Use only the numbers you are given."
                ),
            },
            {
                "role": "user",
                "content": json.dumps(
                    {
                        "destination": destination,
                        "score": round(float(chance), 2),
                        "miles_off_route": round(float(signals["route_deviation_miles"]), 2),
                        "minutes_stopped": round(float(signals["stop_minutes"]), 1),
                        "minutes_late": round(float(signals["eta_slip_minutes"]), 1),
                        "miles_per_hour": round(float(signals["movement_mph"]), 1),
                    }
                ),
            },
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
    with urlopen(request, timeout=4, context=_context()) as response:
        data = json.loads(response.read().decode())
    return data["choices"][0]["message"]["content"]
