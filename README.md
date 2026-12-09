# Byway

Byway is a personal safety companion for a trip you choose to share. You pick a destination and the contacts for that trip. If the trip looks unusual, Byway asks you to check in. You decide what happens next. Two missed check-ins save your latest location and a ping for the contacts whose rules allow it.

Byway does not call or text anyone. Call 911 only opens your phone's dialer.

The deployed app is https://byway-7d03.onrender.com. Choose **Use demo mode**, or sign in as `maya` / `byway-demo`. A free Render service sleeps when it is idle, so the first visit can take about a minute.

Byway is for someone on a walk, a bike or scooter ride, a transit trip, or a rideshare who wants a check-in before they would press an emergency button. The score asks. The person decides. A staffed place nearby is a place with people working, not a crime score and not a guarantee.

## Features

- Accounts, with separate contacts, escalation rules, and trips.
- A safety session for a walk, cycle, transit trip, or rideshare. Cycle uses a bike route, which fits an electric scooter. Monitoring is Cautious, Balanced, or Calm.
- A destination search, a road route, and turn-by-turn directions on the live trip.
- Open, staffed places near you, including restaurants and supermarkets, ranked by safety and distance. Closer places rank higher. Safety here means a staffed public place, not a crime score. You pick the place.
- A logistic regression monitor (`logistic-regression-dev-v1`) that scores the trip and opens a check-in when the score crosses your monitoring level. After two scored trips, a familiar pattern lowers that score and a stop or deviation outside the pattern raises it. The model is not refit on those trips.
- Model Lab, which runs the same model on four sample trips.
- A JSON score for a trip, and a JSON export of a trip.
- A check-in sentence written from the score. An optional language-model API can write that sentence. The logistic regression still decides the check-in.
- A summary of the whole trip, written when the trip ends. It includes check-ins and how you answered, moments that looked unusual, and a recording when the words are clear enough to summarize. Groq writes that summary for a planned trip, after Whisper transcribes a clear recording. Unsafe Mode started on its own is summarized in the app from the saved path and recording. The summary stays in Byway. A phone text is not sent.
- The same trip flows in a React Native app that talks to Django over `/api/`.

## Requirements

Python 3.11. Dependencies are listed in `requirements.txt` (Django 5.2 and scikit-learn).

## Install

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Environment variables

Django's own settings have local defaults. The deployed app sets `BYWAY_GROQ_API_KEY`, so Groq writes the planned-trip summary and Whisper transcribes a clear recording.

| Variable | Default | Purpose |
| --- | --- | --- |
| `DJANGO_SECRET_KEY` | a development-only key | Django secret key. Set this before any real deployment. |
| `DJANGO_DEBUG` | `true` | `true` or `false` |
| `DJANGO_ALLOWED_HOSTS` | `127.0.0.1,localhost` | Comma-separated hosts |
| `BYWAY_LLM_API_KEY` | empty | Optional. See `README_AI.md`. Leave it empty to keep check-in sentences on this machine. |
| `BYWAY_GROQ_API_KEY` | set for the deployed app | Groq key. It writes the planned-trip summary and transcribes a clear recording. |
| `BYWAY_GROQ_BASE_URL` | `https://api.groq.com/openai/v1` | Base URL for that summary. |
| `BYWAY_GROQ_MODEL` | `qwen/qwen3.8-27b` | Chat model for the summary. |
| `BYWAY_GROQ_WHISPER_MODEL` | `whisper-large-v3-turbo` | Transcription model for a saved recording. |

Do not commit a `.env` file. The database file `db.sqlite3` is also ignored.

## Database

On your own machine, with no `DATABASE_URL`, Byway uses SQLite. `migrate` creates `db.sqlite3` in the project folder. The deployed app uses Neon Postgres in AWS us-east-2. Render sets `DATABASE_URL` to the direct Neon connection string.

```bash
python manage.py migrate
```

## Run

```bash
python manage.py runserver 127.0.0.1:8001
```

Open http://127.0.0.1:8001/ and choose **Use demo mode**, or sign in as `maya` / `byway-demo`. Create an account if you want an empty one.

A live trip asks the browser for your location and keeps posting it while that tab is open. A reading worse than 100 meters is skipped. The next point is saved about every 20 seconds, scored against the route, and can open a check-in. If location is denied, the trip waits. It does not use a stand-in address. Somewhere safe searches only after you share that same live location. Place search, the road route, and the open-place list need a network connection. They use OpenStreetMap.

## AI

The monitor and the trip summary are documented in `README_AI.md`.

- Start a safety session. Byway scores new location points on its own and opens a check-in when the score crosses the level you chose. The summary is not shown while that trip is still active.
- End the trip. The trip page shows the summary. Update summary writes it again from the saved trip. An Unsafe Mode record opened from My Trips shows the summary for Unsafe Mode that was started on its own.
- Open **Profile**, then **Model Lab**, and run the sample cases. That page shows the model's probabilities and does not start a trip.

## Phone app

The `mobile/` folder is an Expo app (Android, iOS, and web) for the same Django project. It is not a second backend. Sign-in, trips, place search, check-ins, contacts, and the group outing go through `/api/`.

```bash
cd mobile
npm install
npx expo start
```

Leave Django running on port 8001. The iOS simulator and Expo web use `127.0.0.1`. The Android emulator uses `10.0.2.2`. A physical phone needs your computer's LAN address in `mobile/src/api.js`, and that address in `DJANGO_ALLOWED_HOSTS`, with Django listening on `0.0.0.0:8001`.

Demo sign-in is the same account: `maya` / `byway-demo`.

## Evaluation

`EVALUATION.md` records five runs of the monitor, two failures, and the route-missing change. Those numbers were measured in this project. They are not accuracy, precision, or recall.

## Deploy on Render and Neon

The live site is https://byway-7d03.onrender.com. Render runs this Django project. Neon Postgres stores the accounts and trips. `BYWAY_GROQ_API_KEY` is set on Render, so Groq writes the planned-trip summary and Whisper transcribes a clear recording. `DJANGO_DEBUG` is `false`. Render generated `DJANGO_SECRET_KEY`. The build command is `./build.sh`. The start command is `gunicorn config.wsgi:application --bind 0.0.0.0:$PORT --workers 2`.

The service sleeps after it is idle, and Neon can pause an idle database. The next request wakes both. Audio recordings live on the Render disk and are removed when that service restarts or redeploys. Neon has the demo account, three contacts, and the seeded trips. The rest of the local `db.sqlite3` file was not copied.

To reproduce that deploy, create a Neon project in AWS us-east-2, copy the direct connection string (the host does not contain `-pooler`, and `sslmode=require` stays in the string), and create a Render Blueprint from `render.yaml`. Set `DATABASE_URL` and `BYWAY_GROQ_API_KEY` in Render. Do not commit either value.

## Running it for someone else

Another person can run Byway on their own machine with the install steps above. No GPU is required. Without `DATABASE_URL`, SQLite is the database file created by `migrate`.

Two ways to host the check-in decision:

| Factor | Score on the app server | Hosted language-model API |
| --- | --- | --- |
| Hardware | One CPU. About 1 GB of RAM is enough for Django and scikit-learn. No GPU. The deployed database is Neon Postgres. A local run uses a SQLite file. | The decision would move off the machine. The app server can stay small. |
| Estimated monthly cost | A small always-on host is on the order of $7–25. The score itself adds no per-request fee. | Token fees add up with every check-in. A few hundred scored updates a day is a few dollars. Tens of thousands of updates a day is more, and it depends on the vendor's price. |
| Latency | About 0.06 ms to score four numbers after the model is loaded on this machine. The map and route requests are slower because they leave the machine. | Extra network time, often well under a second, plus the 4 second timeout Byway already uses for the optional sentence. |
| Maintenance | You update Django, scikit-learn, and the host. | You also watch the vendor's outages, price, and model name. |
| Scalability | The score is cheap. The route request and the open-place search are the slow parts. | The score becomes a paid remote call, and a vendor limit can stop check-ins. |
| Privacy | Location points stay in Neon when deployed, or in SQLite on a local run. The score does not send them to a model vendor. | A prompt can leak the destination and the four numbers unless you keep the sentence local. Byway does not send the location trail or a contact's phone number. |

At 10,000 people opening the app in a day, assume 1,000 of them start a trip and each trip posts a location about every 20 seconds for 20 minutes. That is about 60,000 location posts and about 60,000 scores. The score still fits on one CPU. The first bottleneck is the OpenStreetMap route and place requests, which are rate-limited public services. Neon Postgres can take the concurrent writes. Keep the score local. Cache routes, and add a queue only if place search starts timing out. These counts are assumptions, not measured traffic.

The end-of-trip summary is separate from that score. A planned trip makes one Groq summary request when it ends, and a clear recording adds one Whisper request. Location posts do not call Groq. Unsafe Mode started on its own is summarized in the app and does not call Groq.

## Security

- `DJANGO_SECRET_KEY`, `BYWAY_LLM_API_KEY`, and `BYWAY_GROQ_API_KEY` come from the environment. They are not in the repository. `.env` is gitignored. The deployed app sets the Groq key. The summary prompt does not include a phone number or map coordinates. A clear recording is sent to Groq for transcription.
- Forms and the JSON API check the destination, the coordinates, and the password. A bad score vector does not open a check-in.
- The website uses Django login. The phone app uses a signed token that expires after 30 days. A trip is loaded only for the user who owns it.
- Place search is limited to one request every couple of seconds per session. The optional language call times out after 4 seconds and falls back to the local sentence.
- A phone text is not sent. Call 911 only opens the dialer. Byway does not decide that someone is in danger.

## Tests

```bash
python manage.py test
```
