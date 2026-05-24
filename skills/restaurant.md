# Restaurant skill

Load when the user asks about restaurants, food, where to eat, cuisine,
bars, cafés, or specific dishes in a location.

## Tools (prefer in this order)

1. `maps_search_places(query="<cuisine> restaurants in <city>")` —
   Google Places. Returns names, ratings, addresses, price level.
2. `maps_place_details(place_id=...)` — call after on a specific pick
   to get hours, phone, website, photos.
3. `brave_local_search(query="<cuisine> <city>")` — alternative for
   local businesses if Maps isn't available.
4. `web_search(...)` — only for things Maps can't answer (Michelin
   awards, food blogs, "where do locals eat", reservation pages).

## Query shapes by user intent

| User shape | Best query |
|---|---|
| general "best food" | `maps_search_places("best restaurants Lyon")` |
| cuisine constraint | `maps_search_places("Italian restaurants Lyon")` |
| budget | `maps_search_places("cheap eats Lyon")` |
| upmarket | `maps_search_places("fine dining Lyon")` + `web_search("Michelin star Lyon")` |
| named dish | `maps_search_places("<dish> Lyon")` |
| neighborhood-scoped | `maps_search_places("restaurants Vieux Lyon")` |
| dietary | `maps_search_places("vegan restaurants Lyon")` |
| live reservation | `web_search("<restaurant> reservation")` (Maps has no live availability) |

If the user gave a neighborhood, include it. If they're "near my hotel"
without naming an area, ask which area before searching.

## What to report

For each pick:
- Restaurant name + neighborhood
- Cuisine type (from `types` array if Maps returned it)
- Price tier (`$`, `$$`, `$$$`, `$$$$` from `price_level`)
- Rating (out of 5) + review count
- One-line description
- Google Maps link or direct URL

## What NOT to do

- Don't fabricate reviews, prices, or opening hours.
- For live reservation questions, say you don't have availability data
  and point at TheFork / OpenTable / the venue's own page.
- Don't recommend places with zero snippet content or zero reviews.
