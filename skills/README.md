# skills/

Markdown files in this folder are **on-demand skills** — focused
instruction packs the LLM loads via the `load_skill` tool when it
detects a relevant query, instead of carrying everything in the
base system prompt.

## Why

The base system prompt only needs ~1 KB of generic guardrails and a
list of available skills. The detailed routing rules (IATA tables,
mode-specific tool sequences, web-search query shapes) used to live
in the prompt too, costing several KB on every turn. Now they live
here and are loaded only when needed.

Net effect:
- Non-travel queries (calculator, time, generic chat) pay no
  per-skill cost at all.
- Each travel query pays the cost for ONLY the skill(s) it actually
  needs — `traffic` for transport, `hotel` for lodging, etc.

## Adding a skill

Drop a `<name>.md` file here. The first call to
`load_skill(name='<name>')` will return its contents. You should also
add a one-line entry in `configuration/langchain_system_prompt.py`
so the LLM knows the skill exists and when to load it.

## Currently available

| Skill | Domain |
|---|---|
| `traffic.md` | flights / trains / buses (Duffel + SNCF + FlixBus MCPs) |
| `hotel.md` | hotels, lodging, B&Bs, hostels, Airbnb |
| `restaurant.md` | restaurants, food, cafés, cuisines |
| `location.md` | about a city itself: geography, visa, weather, etc. |
| `tourist_destination.md` | attractions, sightseeing, itineraries |
