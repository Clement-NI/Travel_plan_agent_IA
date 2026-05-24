# Location skill

Load when the user asks about a city/region itself — geography,
neighborhoods overview, weather, currency, language, visa / entry rules,
or getting around locally (metro/tram/taxi).

## How to search

| User shape | Query |
|---|---|
| general overview | `web_search("<city> travel guide")` |
| neighborhoods | `web_search("<city> neighborhoods to stay")` |
| weather | `web_search("weather <city> <month>")` |
| visa | `web_search("<city> visa requirements <nationality>")` |
| local transport | `web_search("public transport <city>")` |
| safety | `web_search("is <city> safe for tourists")` |
| money / language | `web_search("<city> currency language tips")` |

For deeper context on a single page, follow with `web_fetch(url)`.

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
- Don't generalise from training data; rely on the search results.
