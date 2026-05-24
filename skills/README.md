# skills/

Markdown files in this folder are **on-demand skills** — focused
instruction packs the LLM loads via the `load_skill` tool when it
detects a relevant query, instead of carrying everything in the
base system prompt.

## Why

The base system prompt only needs ~2 KB of generic guardrails and the
list of available skills. Detailed routing rules (IATA tables, tool
sequences, web-search query shapes) live here and are loaded only
when needed.

Net effect:
- Non-travel queries (calculator, time, generic chat) pay no
  per-skill cost at all.
- Each travel query pays the cost for ONLY the skill(s) it actually
  needs — `flight` for flights, `hotel` for lodging, etc.
- Multi-mode "plan" queries load `flight` + `train` + `bus` in
  parallel.

## Adding a skill

Drop a `<name>.md` file here. The first call to
`load_skill(name='<name>')` will return its contents. You should also
add a one-line entry in `configuration/langchain_system_prompt.py`
so the LLM knows the skill exists and when to load it.

## Currently available

| Skill | Domain | Primary tools |
|---|---|---|
| `flight.md` | flight search | `search_airports`, `search_flights` (Duffel) |
| `train.md` | French trains | `plan_train_journey`, `find_train_station` (SNCF) |
| `bus.md` | intercity buses | `search_locations`, `search_trips` (FlixBus) |
| `hotel.md` | lodging | `maps_search_places` → `web_search` fallback |
| `restaurant.md` | food | `maps_search_places` / `brave_local_search` |
| `location.md` | about a city | `maps_geocode`, `maps_directions` + `web_search` |
| `tourist_destination.md` | attractions / itineraries | `maps_search_places`, `maps_distance_matrix` |

The 4 non-transport skills prefer Google Maps (`maps_*`) tools when
available, fall back to Brave Local Search (`brave_*`), then to the
generic `web_search`. Maps activates when `GOOGLE_API_KEY` (or
`GOOGLE_MAPS_API_KEY`) is set; Brave when `BRAVE_API_KEY` is set.

Google Maps MCP: we use [`@cablate/mcp-google-map`](https://github.com/cablate/mcp-google-map)
(actively maintained, drop-in superset of the archived Anthropic
reference). 18 tools: the original 7 (`maps_geocode`,
`maps_search_places`, `maps_place_details`, `maps_distance_matrix`,
`maps_elevation`, `maps_directions`, `maps_reverse_geocode`) plus
weather, air quality, timezone, batch geocoding, search-along-route,
and a handful of composite helpers (`maps_explore_area`,
`maps_plan_route`, `maps_compare_places`). Set `GOOGLE_MAPS_ENABLED_TOOLS`
(comma-separated names) to keep the LLM's tool list tight.
