# Location skill

Load when the user asks about a city/region itself — geography,
neighborhoods overview, weather, currency, language, visa / entry rules,
or getting around locally (metro/tram/taxi).

## Tools (prefer in this order)

1. `maps_geocode(address="<city>")` — confirms the city exists, gives
   you coordinates + structured address components.
2. `maps_search_places(query="<city> landmarks")` or
   `maps_search_places(query="<city> neighborhoods")` — for
   structural overview.
3. `maps_weather(...)` — current weather + short forecast for a
   location.
4. `maps_air_quality(...)` — air quality index when relevant
   (e.g. asthma, sensitive travellers).
5. `maps_timezone(...)` — timezone of a location (useful for
   cross-timezone trip planning).
6. `maps_directions(origin=..., destination=..., mode="transit")` —
   for "how do I get from X to Y within the city".
7. `maps_distance_matrix(origins=..., destinations=...)` — when the
   user is comparing locations.
8. `brave_web_search(...)` or `web_search(...)` — for things Maps
   can't answer: visa rules, safety advisories, currency, language,
   cultural tips, news, historical weather averages.

## Query shapes by user intent

| User shape | Best route |
|---|---|
| general overview | `maps_geocode("<city>")` then `web_search("<city> travel guide")` |
| neighborhoods | `maps_search_places("<city> neighborhoods to stay")` |
| current weather | `maps_weather(location=...)` |
| seasonal weather averages | `web_search("weather <city> <month>")` |
| air quality | `maps_air_quality(location=...)` |
| timezone | `maps_timezone(location=...)` |
| visa / entry rules | `web_search("<city> visa requirements <nationality>")` |
| local transport network | `maps_directions(<A>, <B>, mode="transit")` |
| safety | `web_search("is <city> safe for tourists")` |
| money / language | `web_search("<city> currency language tips")` |

For deeper context on a specific page found by `web_search`, follow
with `web_fetch(url)`.

## What to report

- Synthesise 2-3 top results into a concise paragraph per sub-question.
- Cite sources inline as bare URLs.
- If the user asked something hyper-specific (e.g., "is it safe to walk
  alone at night in district X?"), do NOT generalise — quote what the
  sources say and acknowledge the limit.

## What NOT to do

- Don't use `web_search` for transport BETWEEN cities — that's the
  `flight` / `train` / `bus` skills (`search_flights`,
  `plan_train_journey`, `search_trips`).
- Don't generalise from training data; rely on tool results.
