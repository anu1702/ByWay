# Byway AI

The deployed app is https://byway-7d03.onrender.com. Sign in with demo mode. The check-in score runs on that server. Ending a planned trip there writes the Groq summary described below.

## Model

`logistic-regression-dev-v1` is a scikit-learn `Pipeline`: `StandardScaler` then `LogisticRegression`.

It is fit in memory, when the process starts, on 15 hand-specified trips. The four Model Lab trips are not in that fit. There is no measured accuracy, precision, or recall for this model. Model Lab shows the probabilities the pipeline actually returns.

Features, in order:

1. Route deviation in miles.
2. Stop duration in minutes.
3. ETA slip in minutes.
4. Movement in miles per hour.

A check-in opens when the anomaly probability reaches the monitoring threshold:

- Cautious: 0.35
- Balanced: 0.50
- Calm: 0.70

This model stays local. It does not call a hosted AI API, so a trip's location is not sent to an outside model.

## Why this model

The decision is a yes-or-no check-in from four numeric signals. Logistic regression is small, runs on CPU, and returns a probability the monitoring levels can share. A hosted language model would add cost and would send location-related data off the machine for a decision that does not need generated text.

## Workflow

1. The live trip posts a location to `/sessions/<id>/location/`. The page asks the browser for that point and repeats it about every 20 seconds while the tab is open. If location is denied, no point is sent.
2. Updates with accuracy worse than 100 meters are ignored.
3. Saved points are read about every 20 seconds.
4. Stop time and movement are computed from those points.
5. If you picked a place from the search, Byway already has its pin. Otherwise the first accepted point looks up the destination. That same update asks for a road route. The request sends the start point and destination to the routing service. Later points stay in Byway.
6. Deviation is the distance from the latest point to that route, after a small allowance that is wider for a rideshare. A cycle uses the bike route and the same allowance as transit. Arrival slip compares the time already used plus the time left on the route with the original estimate.
7. If no route is found, deviation stays at 0. A stop under 20 minutes also leaves lateness at 0. A stop of 20 minutes or more is copied into lateness so the score can see it.
8. The pipeline returns a probability. That fit does not change.
9. If this person already has two scored trips, Byway compares the stop and the deviation with those trips. The same type and destination are used when there are two of them. A familiar pattern lowers the probability. A stop or deviation well outside the pattern raises it.
10. The score is saved. If it crosses the trip's threshold, Byway opens a check-in.
11. The saved score includes one sentence about the strongest signal. That sentence is written on this machine from the four numbers, the score, and the destination name. It does not add a new decision.
12. If `BYWAY_LLM_API_KEY` is set, Byway asks an OpenAI-compatible chat endpoint for that sentence and sends only the destination name and the four numbers. It does not send the location trail or a contact's phone number. The call times out after 4 seconds. A missing key, a refused connection, or a bad response keeps the local sentence. The logistic regression still decides whether to check in.

The same pipeline scores the Model Lab cases. That page does not open a check-in.

`GET /sessions/<id>/score.json` returns the current score and that sentence without opening a check-in. It asks for two location updates first.

## Trip summary

Ending a planned trip, or choosing Update summary on that ended trip, writes a recap and saves it on the session. The live trip page does not show it while the trip is active. Ending Unsafe Mode that was started on its own also writes a recap. That recap is on the Unsafe Mode page opened from My Trips. The live Unsafe Mode screen does not show it.

The recap covers the check-ins and how the person answered, moments that looked unusual, and a recording when the words are clear. A moment counts as unusual when the saved score is an anomaly, the point is at least 0.35 miles off the route, the stop is at least 8 minutes, or the arrival is at least 10 minutes late. The summary does not decide that the person is unsafe, and it does not send a phone text.

The deployed app sets `BYWAY_GROQ_API_KEY`. Groq writes the recap for a planned trip. The chat model is `qwen/qwen3.8-27b` unless `BYWAY_GROQ_MODEL` names another one. The call sends the destination name, the trip type, the monitoring level, check-in times and answers, the unusual moments, and a transcript when one is clear. It does not send a phone number or map coordinates. The timeout is 20 seconds.

Unsafe Mode started on its own is summarized in the app. That recap says it was on its own, when it started, how many location points were saved, and what happened with the recording. It does not call Groq.

Groq Whisper (`whisper-large-v3-turbo`) transcribes a saved recording before the summary is written. Byway sends at most the three newest clips, skips a clip over 1.5 MB, and stops after about 24 seconds. A transcript shorter than eight words, or one that does not end as a sentence, is dropped. The summary then says a short recording was saved and the words were not clear enough to summarize. It does not quote the fragment.

| Variable | Default | Purpose |
| --- | --- | --- |
| `BYWAY_GROQ_API_KEY` | set for the deployed app | Groq key. It writes the planned-trip summary and transcribes a clear recording. |
| `BYWAY_GROQ_BASE_URL` | `https://api.groq.com/openai/v1` | Base URL for those calls. |
| `BYWAY_GROQ_MODEL` | `qwen/qwen3.8-27b` | Chat model for the summary. |
| `BYWAY_GROQ_WHISPER_MODEL` | `whisper-large-v3-turbo` | Transcription model. |

## Optional check-in sentence

| Variable | Default | Purpose |
| --- | --- | --- |
| `BYWAY_LLM_API_KEY` | empty | Optional key. Empty means the local sentence is used. |
| `BYWAY_LLM_BASE_URL` | `https://api.openai.com/v1` | OpenAI-compatible base URL. |
| `BYWAY_LLM_MODEL` | `gpt-4o-mini` | Model name sent to that endpoint. |

## Limits

- If the routing service is unavailable and the stop is shorter than 20 minutes, deviation and arrival slip stay at 0. A stop of 20 minutes or more is copied into arrival slip, because leaving lateness at 0 hid that stop. Before that change, a 25-minute stop with no route scored 0.4455: Cautious checked in and Balanced stayed on track. After the change, the same stop scores about 0.92 and Balanced checks in. An 8-minute stop with the same copy is about 0.23 and stays on track.
- Location updates stop when the session screen closes. The trip does not use a stand-in address.
- The training examples were written by hand. They are not a record of real trips.
- Closing the browser tab ends location updates.
- A phone text is not sent. Pings are stored in Byway.
- The trip summary is a recap of a finished trip. It does not open a check-in and it does not change the score.

## If scoring fails

Missing location updates return a message and leave the trip on track. A bad feature vector returns an error and does not open a check-in. The model itself stays on this machine. The route request can fail, and then scoring continues from stop time and movement.
