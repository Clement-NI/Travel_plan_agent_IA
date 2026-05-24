# Train skill

Load when the user mentions trains, TGV, rail, SNCF, OUIGO, Intercités,
or TER. Tools: `plan_train_journey`, `find_train_station`.

## Tools

```
plan_train_journey(from_city=<city>, to_city=<city>,
                    departure_date='YYYY-MM-DD')
```

- City names in plain English/French. SNCF picks the right departure
  station automatically (`Paris → Bordeaux` uses Montparnasse,
  `Paris → Lyon` uses Gare de Lyon, etc.).
- `departure_date`: ISO `YYYY-MM-DD`. Use the year from `current_time`.

```
find_train_station(query=<ambiguous name>)
```

- Use only if the user's input is ambiguous (e.g., "Lille" → "Lille
  Flandres" vs "Lille Europe"). Pass the resolved name back to
  `plan_train_journey`.

## Coverage

- All ~3000 French stations.
- Cross-border services: `Paris ↔ Barcelona / Brussels / Geneva /
  Frankfurt`.
- Forward window: SNCF Open Data exposes ~3 weeks ahead. Beyond that
  the tool returns `dataset doesn't extend that far` — DON'T retry
  with a different year; tell the user trains aren't yet bookable.

## What to report

Render results under a `### 🚆 Trains` heading. Each journey should show
departure / arrival stations + times, duration, transfers if any, and
train type (TGV / Intercités / TER).

## What NOT to do

- Don't fall back to `web_search` for SNCF schedules — the tool has live
  Navitia data.
- Don't bump the year when SNCF says "dataset doesn't extend" — that
  message means the date is out of range, not that the year is wrong.
