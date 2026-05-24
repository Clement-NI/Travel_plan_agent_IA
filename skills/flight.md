# Flight skill

Load when the user mentions flights, flying, planes, airlines, or
airfare. Tools: `search_airports` (city → IATA), `search_flights`
(Duffel-backed, real prices).

## Resolve the city first

If the user gave a city name and you don't know its IATA code (it's not
in the table below), call `search_airports` first:

```
search_airports(query=<city or airport name>, limit=5)
```

Returns a list `<IATA>  <name>  (<city>, <country>)`. Pick the
airport that matches the user's city; pass its IATA into `search_flights`.

## Search flights

```
search_flights(type='one_way', origin=<IATA>, destination=<IATA>,
                departure_date='YYYY-MM-DD')
```

- `origin` / `destination`: **3-letter IATA codes**, never city names.
- `departure_date`: ISO `YYYY-MM-DD`. Use the year from `current_time`.
- `type`: `one_way` | `round_trip` | `multi_city`. Default `one_way`.

For round trips add `return_date='YYYY-MM-DD'`. For multi-city, pass a
`segments` list — see the tool's own schema for details.

## IATA codes

```
Paris=CDG (also ORY), Lyon=LYS, Marseille=MRS, Toulouse=TLS, Nice=NCE,
Bordeaux=BOD, Nantes=NTE, Strasbourg=SXB,
Berlin=BER, Madrid=MAD, Barcelona=BCN, Rome=FCO, Milan=MXP, Naples=NAP,
London=LHR (also LGW, STN), Amsterdam=AMS, Frankfurt=FRA, Munich=MUC,
Brussels=BRU, Vienna=VIE, Zurich=ZRH, Geneva=GVA, Lisbon=LIS, Athens=ATH,
Copenhagen=CPH, Stockholm=ARN, Oslo=OSL, Helsinki=HEL, Dublin=DUB,
Warsaw=WAW, Prague=PRG, Budapest=BUD, Istanbul=IST.
```

For a city not listed: call `search_airports(query=<city>)` to get the
IATA code, then pass it into `search_flights`. If `search_airports`
returns no matches, report that the city isn't covered.

## What to report

Render results under a `### ✈ Flights` heading. Each offer should show
carrier, departure/arrival times, duration, stops, total price.

## What NOT to do

- Don't fall back to `web_search` for prices or schedules — `search_flights`
  has real Duffel inventory.
- Don't fabricate prices the tool didn't return.
- Don't use city names as origin/destination — only IATA codes.
