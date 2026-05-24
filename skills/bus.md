# Bus skill

Load when the user mentions buses, coaches, or FlixBus. Two FlixBus
tools, called in sequence: `search_locations`, then `search_trips`.

## Call pattern

```
1. search_locations(query=<origin city>)         → list of stops
2. search_locations(query=<destination city>)    → list of stops
3. search_trips(from_id=<id>, to_id=<id>,
                date='YYYY-MM-DD', adult=1)
```

From each `search_locations` result list, pick the **highest-`importance`
non-airport** stop whose `city` matches the requested city. Skip entries
whose `name` contains "Airport".

`date` is ISO `YYYY-MM-DD`. The adapter rewrites it to FlixBus's required
`DD.MM.YYYY` format automatically — don't try to pre-format it.

## What to report

Render results under a `### 🚌 Buses` heading. Each trip should show
departure / arrival stops + times, duration, transfers, and price.

## What NOT to do

- Don't pass airport stops as `from_id` / `to_id` unless the user
  specifically asked for the airport.
- Don't reformat the date — pass ISO.
- Don't fall back to `web_search` for bus schedules — FlixBus is live.
