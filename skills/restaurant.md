# Restaurant skill

Load when the user asks about restaurants, food, where to eat, cuisine,
bars, cafés, or specific dishes in a location.

## How to search

| User shape | Query |
|---|---|
| general "best food" | `web_search("best restaurants Lyon")` |
| cuisine constraint | `web_search("best Italian restaurants Lyon")` |
| budget tier | `web_search("cheap eats Lyon")` |
| upmarket | `web_search("Michelin star restaurants Lyon")` |
| named dish | `web_search("best <dish> Lyon")` |
| neighborhood-scoped | `web_search("restaurants Vieux Lyon")` |
| dietary | `web_search("vegan restaurants Lyon")` |

If the user gave a neighborhood, include it. If they're already on
location ("near my hotel"), ask which hotel/area before searching.

## What to report

For each pick:
- Restaurant name + neighborhood
- Cuisine type
- Price tier if mentioned (€ / €€ / €€€)
- One-line description
- URL

## What NOT to do

- Don't fabricate reviews, prices, or opening hours.
- For live reservation questions ("can I book tonight?"), say you don't
  have availability data and point at TheFork / OpenTable / the venue's
  own page.
- Don't recommend places with zero snippet content.
