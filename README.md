# Bustos Village Strategy

A lightweight browser strategy game set in Bustos, Bulacan. It displays the
municipality's 14 barangay boundaries and simulates land purchases, village
building, resident growth, daily production, and level-based borrowing.

## Run the prototype

Open `index.html` in a modern browser. The satellite imagery is loaded from
Esri's World Imagery service and therefore requires an internet connection;
the game and its boundary map remain usable if imagery is unavailable.

## Current features

- Browse satellite imagery and select barangays on the map or from the list.
- Start with a ready-made home, farm, 1,000 sqm starter holding, four virtual
  plots, resources, and ₱1.5M treasury. Older saves receive a one-time starter
  grant while keeping existing progress.
- Buy land to claim more space, then select an empty green plot and build.
  The 10×10 plot grid is an illustrative game board, not actual property
  boundaries.
- Construct houses, farms, markets, and lumber yards on owned land.
- Advance game days to collect market income, produce food and wood, and accrue
  loan interest.
- Earn experience from land purchases, buildings, and game days to level up.
- Follow the animated shared-road network linking all 14 barangays; roads are
  separate infrastructure and never count as owned land.
- Drag to pan, use the wheel or zoom buttons, click village markers, and reset
  the map view.
- View approximate boundary area in square metres.
- Edit the prototype land price per square metre for each barangay.
- Start with ₱1,500,000 and borrow up to the current level's outstanding-credit
  cap (₱1,500,000 at level 1); repaying loans frees credit.
- Borrow and repay prototype loans from fictionalized Philippine bank brands.
- Daily promo APRs and daily interest accrual are simulated locally in the
  browser; loans retain their APR from the day they were taken.
- Game state is saved in browser local storage.

## Core game rules

- Each land purchase claims one selected virtual plot and adds the entered
  square metres to the village holding. Road links are generated separately
  between every barangay; they are shared, free to use, and never included in
  owned land or building area.
- A house costs ₱100,000, 30 wood, and 100 sqm, and adds four villagers. A farm
  costs ₱180,000, 20 wood, and 250 sqm, and produces 15 food per day. A market
  costs ₱260,000, 35 wood, and 150 sqm, and earns ₱12,000 per day. A lumber
  yard costs ₱150,000, 25 wood, and 200 sqm, and produces 20 wood per day.
- Each game day charges one day of loan interest, consumes one food per
  villager, collects market income, and applies farm/lumber production.
- Land purchases award 25 XP, buildings award 30 XP, and ending a day awards
  5 XP. Level thresholds are 0, 100, 250, 450, and 700 XP; borrowing caps are
  ₱1.5M, ₱3M, ₱5M, ₱8M, and ₱12M respectively. The cap applies to combined
  outstanding loans.

## Rebuild the map

The generated map is `index.html`. To regenerate it after changing the source
boundaries or prototype prices, run:

```sh
python3 tools/build_bustos_map.py
```

The generator uses only the Python standard library. Source boundaries are in
`data/bustos_barangays.geojson`.

## Data and economy notes

Barangay areas are calculated from the supplied GeoJSON polygons using an
equal-area projection. They are GIS estimates, not cadastral survey areas.
The source GeoJSON contains OpenStreetMap relation identifiers; attribution is
included in the map. OpenStreetMap data is available under the Open Database
License (ODbL).

Land prices, bank APRs, promotions, credit tiers, game plots, and resident
markers are illustrative game content. The plot grid is not cadastral data, and
the simulated NPCs are not real residents or a complete resident registry.
Nothing is verified current property information, an actual bank product, or
financial advice. The prototype does not connect to banks, a server, or other
players.
