# Tourist destination skill

Load when the user asks about things to do, attractions, sightseeing,
museums, landmarks, "what to see in <city>", day trips, or itineraries
WITHIN a city.

## Tools (prefer in this order)

1. `maps_search_places(query="attractions in <city>")` — Google Places.
   Returns landmarks, museums, parks with ratings.
2. `maps_place_details(place_id=...)` — call after on a specific pick
   to get opening hours, website, photos, full address.
3. `maps_distance_matrix(...)` — for itinerary planning, to group
   attractions by travel time.
4. `maps_batch_geocode(...)` — resolve up to 50 addresses in one call.
   Use when building a multi-stop itinerary so you don't burn N round
   trips on individual `maps_geocode` calls.
4. `brave_local_search(query="<attraction type> <city>")` — fallback
   for local places if Maps isn't available.
5. `web_search(...)` — for thematic guides Maps can't surface:
   "<city> with kids", "3 days in Rome", seasonal events, free things
   to do, tickets / advance booking advice.

## Query shapes by user intent

| User shape | Best route |
|---|---|
| general | `maps_search_places("top attractions Lyon")` |
| time-boxed | `web_search("things to do Lyon weekend")` + `maps_search_places(...)` |
| budget | `web_search("free things to do Lyon")` |
| specific landmark | `maps_search_places("<landmark>")` + `maps_place_details(...)` |
| audience | `web_search("Lyon with kids")`, `("Lyon couples")`, `("Lyon solo")` |
| seasonal | `web_search("Lyon December events")` |
| itinerary planning | `maps_search_places("attractions Lyon")` + `maps_distance_matrix(...)` to cluster |

For itinerary planning ("3 days in Rome"), structure the reply BY DAY,
listing 2-4 sites per day grouped by neighborhood so the user doesn't
zig-zag the city. Use `maps_distance_matrix` to verify groupings make
geographic sense.

## What to report

For each attraction:
- Name + neighborhood
- Rating (out of 5) + review count if Maps returned them
- Why it's worth visiting (one line)
- Practical: rough visit duration, free vs paid, advance booking needed
- Google Maps link or official URL

For itineraries: brief intro, then `### Day 1`, `### Day 2`, … with
attractions listed under each.

## What NOT to do

- Don't pad with generic descriptions you'd write without sources.
- Don't recommend booking links you didn't actually retrieve.
- Don't extend this to inter-city transport (use the `flight` / `train`
  / `bus` skills).
