# Vibration Trend Classification and Onset Estimation

[![make.fun](https://make.fun/badge/u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08.svg)](https://make.fun/competitions/u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08)
[![rank](https://make.fun/badge/u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08/rank/enji186.svg)](https://make.fun/competitions/u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08)
[![reward](https://make.fun/badge/u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08/reward/enji186.svg)](https://make.fun/competitions/u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08)

`main.py` (Python 3.13 standard library only) reads one JSON line per
`.in` file from `MAKEFUN_INPUT_DIR` (default `/input`) and writes
`{"label": ..., "onset_time": ...}` to the matching `.out` file in
`MAKEFUN_OUTPUT_DIR` (default `/output`).

## Approach

1. **Active readings:** inactive periods log a low floor. The floor is
   split off at the largest log-value gap, but only when the low cluster
   is genuinely low in absolute terms and is not a spike (upper cluster
   bounded in time by low readings) or a step (a pure low prefix whose
   median is not far below the upper median).
2. **Rules A/B:** fewer than 15 active readings, or an active span under
   14 days, gives `insufficient_data`.
3. **De-glitching:** a window-5 median filter on log values drops isolated
   sensor glitches for detection (glitch timestamps still count for A/B).
4. **Departure scan:** a 20-reading pre median vs a 10-reading post
   median on de-glitched log values. A departure needs either an abrupt
   jump (first 3 readings 15% above baseline) or a large sustained rise
   (10-reading median 35% up), so single operating-level blocks and
   daily/weekly cycles do not trigger. A departure that returns to
   baseline is a restart transient and scanning resumes past it.
5. **Rule C:** a tail-only departure of 2–5 elevated readings within
   7 days of the end gives `insufficient_data`; confirmed changes need
   ≥6 pre-onset readings spanning ≥10 days and ≥7 post-onset readings
   spanning ≥14 days.
6. **Onset:** the first pair of consecutive raw readings above 12% over
   the pre-change baseline, near the scan trigger.
7. **Classification:** spike if the post-onset peak recovers most of the
   way toward baseline; otherwise a rise if the end level is still well
   above the settled mid-post level, else a step to a persistent plateau;
   no departure means `no_change`.

Validated 8/8 against the kit's own checker on the public examples, with
byte-identical output across repeated runs.

https://make.fun/?ref=sanbg0sm
