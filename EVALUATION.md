# Evaluation

These measurements are from this repository. The same monitor is what https://byway-7d03.onrender.com runs on a live trip and in Model Lab.

These runs were executed in this repository on December 8, 2026. The first four inputs are the Model Lab cases. The fifth is a 25-minute stop with no route, after the change described below. The model is `logistic-regression-dev-v1`. The numbers are probabilities and decisions. They are not accuracy, precision, or recall.

Warm scoring, after the pipeline is loaded, took about 0.06 ms per call on this machine. The first batch of 20 calls, which also loads the pipeline, averaged 0.81 ms.

| Test | Input | Expected behavior | Actual output | Quality (1–10) | Latency |
| --- | --- | --- | --- | --- | --- |
| 1 | Deviation 0.15 mi, stop 4 min, late 2 min, 2.5 mph | On track at Cautious, Balanced, and Calm | Probability 0.1346. On track at all three levels. | 9 | 0.06 ms warm |
| 2 | Deviation 0.8 mi, stop 25 min, late 30 min, 0.1 mph | Check-in at all three levels | Probability 0.9896. Check-in at all three levels. | 9 | 0.06 ms warm |
| 3 | Deviation 0.05 mi, stop 12 min, late 10 min, 0 mph | Check-in only at Cautious | Probability 0.4939. Check-in at Cautious. On track at Balanced and Calm. | 8 | 0.06 ms warm |
| 4 | Deviation 1.2 mi, stop 1 min, late 20 min, 3 mph | Check-in at all three levels | Probability 0.8585. Check-in at all three levels. | 8 | 0.06 ms warm |
| 5 | Two location points, 25 minutes apart, same place, no route | A long stop should ask for a check-in at Balanced, not only at Cautious | Stop 25 min copied into lateness. Probability about 0.9217. Check-in at all three levels. | 8 | under 1 ms |

Quality here means how well the decision matches the expected check-in for that input. It is not a measure of real-world safety.

## Failures

**A short feature vector is rejected.** `probability([1, 2, 3])` raises `ValueError: Four finite signals are required.` in under 0.01 ms. The live trip returns an error and does not open a check-in. The impact is that a broken update cannot force a check-in. The vector still has to be built correctly by the view. A clearer message on the trip page would help the person see why the score did not update.

**Place search depends on a public routing service.** If OpenStreetMap does not return a route, deviation stays 0. Before the change below, a 25-minute stop in that situation scored 0.4455, so Balanced stayed on track. The person could be standing still and only Cautious would ask. The impact is a missed check-in on the recommended level. The route service can also be slow or refuse a request, and then the map has no line.

## Improvement

Before: a 25-minute stop with no route kept lateness at 0 and scored 0.4455. Cautious checked in. Balanced stayed on track.

Modification: when no route is available and the stop is at least 20 minutes, that stop is copied into lateness before scoring.

After: the same stop scores about 0.9217 and Balanced checks in. An 8-minute stop copied the same way scores about 0.2294 and stays on track at every level, so a short pause does not become a check-in. `trips.tests.MonitorTests.test_a_long_stop_without_a_route_counts_as_late` locks the 25-minute case.

## Trip summary

The five tests above measure the check-in score. The trip summary is a separate Groq recap written when a planned trip ends. It is not one of these five tests, and this file does not give it a quality score. The workflow is in `README_AI.md`.
