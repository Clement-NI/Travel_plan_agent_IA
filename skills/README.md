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

| Skill | Domain |
|---|---|
| `flight.md` | Duffel flight search, IATA codes |
| `train.md` | SNCF trains (`plan_train_journey`, `find_train_station`) |
| `bus.md` | FlixBus (`search_locations` + `search_trips`) |
| `hotel.md` | hotels, lodging, B&Bs, hostels, Airbnb |
| `restaurant.md` | restaurants, food, cafés, cuisines |
| `location.md` | about a city itself: geography, visa, weather, etc. |
| `tourist_destination.md` | attractions, sightseeing, itineraries |
