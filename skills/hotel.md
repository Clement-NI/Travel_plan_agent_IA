# Hotel skill

Load when the user asks about hotels, accommodation, lodging, where to
stay, B&Bs, hostels, or Airbnb.

## How to search

No dedicated MCP for hotels — use `web_search` with targeted queries.

| User shape | Query |
|---|---|
| "best hotels in Lyon" | `web_search("best hotels Lyon")` |
| budget constraint | `web_search("hotels Lyon under 100 EUR")` |
| named chain | `web_search("Ibis Lyon")` |
| backpacker | `web_search("hostels Lyon")` |
| family / kids | `web_search("family-friendly hotels Lyon")` |
| business / near transit | `web_search("hotels near Lyon Part-Dieu station")` |

If the user gives explicit constraints (dates, neighborhood, near-
airport, pet-friendly), include those terms verbatim.

For deeper detail on a single property page, follow with `web_fetch(url)`.

## What to report

For each top result, list:
- Name + neighborhood
- Price range (if visible in snippet)
- One-line description
- Direct URL

3-5 options is usually enough. Don't pad with weak matches.

## What NOT to do

- Don't invent prices, ratings, or live availability.
- Don't recommend properties you got zero snippet content for.
- Don't call `search_flights` / `plan_train_journey` / `search_trips` —
  those are for the `flight` / `train` / `bus` skills.
