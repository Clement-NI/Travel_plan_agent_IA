# Tourist destination skill

Load when the user asks about things to do, attractions, sightseeing,
museums, landmarks, "what to see in <city>", day trips, or itineraries
WITHIN a city.

## How to search

| User shape | Query |
|---|---|
| general | `web_search("top attractions <city>")` |
| time-boxed | `web_search("things to do <city> weekend")` |
| budget | `web_search("free things to do <city>")` |
| specific landmark | `web_search("<landmark> visiting hours tickets")` |
| audience | `web_search("<city> with kids")`, `("<city> couples")`, `("<city> solo")` |
| seasonal | `web_search("<city> December events")` |

For itinerary planning ("3 days in Rome"), structure the reply BY DAY,
listing 2-4 sites per day grouped by neighborhood so the user doesn't
zig-zag the city.

## What to report

For each attraction:
- Name + neighborhood
- Why it's worth visiting (one line)
- Practical: rough visit duration, free vs paid, advance booking needed
- URL

For itineraries: brief intro, then `### Day 1`, `### Day 2`, … with
attractions listed under each.

## What NOT to do

- Don't pad with generic descriptions you'd write without sources.
- Don't recommend booking links you didn't actually retrieve.
- Don't extend this to inter-city transport (use the `flight` / `train`
  / `bus` skills).
