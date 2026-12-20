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
- Buy land, then inspect an illustrative 10×10 game-plot grid and simulated
  NPC residents for the selected barangay. Each purchase claims one virtual
  plot; the grid does not represent actual property boundaries.
- Construct houses, farms, markets, and lumber yards on owned land.
- Advance game days to collect market income, produce food and wood, and accrue
  loan interest.
- Earn experience from land purchases, buildings, and game days to level up.
- View approximate boundary area in square metres.
- Edit the prototype land price per square metre for each barangay.
- Start with ₱1,500,000 and borrow up to the current level's outstanding-credit
  cap (₱1,500,000 at level 1); repaying loans frees credit.
- Borrow and repay prototype loans from fictionalized Philippine bank brands.
- Daily promo APRs and daily interest accrual are simulated locally in the
  browser; loans retain their APR from the day they were taken.
- Game state is saved in browser local storage.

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
