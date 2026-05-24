# Hotel skill

Load when the user asks about hotels, accommodation, lodging, where to
stay, B&Bs, hostels, or Airbnb.

## Tools (prefer in this order)

1. `maps_search_places(query="hotels in <city>")` — Google Places.
   Returns names, ratings, addresses, types. Best for "find me
   hotels in X".
2. `maps_place_details(place_id=...)` — call after `maps_search_places`
   on a specific result to get phone, hours, full address, website.
3. `brave_local_search(query="hotels <city> <neighborhood>")` —
   alternative for local businesses if Maps isn't available.
4. `web_search(...)` — only when both above are unavailable, or when
   the question is about something Maps can't answer
   (price comparison, "best deal", booking sites).

## Query shapes by user intent

| User shape | Best query |
|---|---|
| "best hotels in Lyon" | `maps_search_places("hotels Lyon")` |
| budget tier | `maps_search_places("budget hotels Lyon")` + filter by `price_level` if returned |
| named chain | `maps_search_places("Ibis Lyon")` |
| hostels | `maps_search_places("hostels Lyon")` |
| family / kids | `maps_search_places("family-friendly hotels Lyon")` |
| near transit | `maps_search_places("hotels near Lyon Part-Dieu")` |
| live price comparison | `web_search("hotels Lyon under 100 EUR")` (Maps has no prices) |

## What to report

For each result, list:
- Name + neighborhood / address
- Rating (out of 5) + review count if Maps returned them
- Price tier (`$`, `$$`, `$$$`) if available
- One-line description
- Google Maps link (`https://www.google.com/maps/place/?q=place_id:<id>`)
  or direct property URL

3-5 options is usually enough. Don't pad with weak matches.

## What NOT to do

- Don't invent prices, ratings, or live availability — only cite what
  the tool returned.
- Don't call `search_flights` / `plan_train_journey` / `search_trips` —
  those are for the `flight` / `train` / `bus` skills.
- Don't use `web_search` for booking platforms (Booking.com, Hotels.com)
  if Maps already gave you direct property URLs.
