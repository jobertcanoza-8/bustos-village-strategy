# Bustos Village Strategy

A lightweight, offline-friendly prototype for a village strategy game set in
Bustos, Bulacan. The current prototype displays the municipality's 14 barangay
boundaries and demonstrates an early land-purchase and loan economy.

## Run the prototype

Open `index.html` in a modern browser. No build step or external map service is
required.

## Current features

- Select barangays on the map or from the barangay list.
- View approximate boundary area in square metres.
- Edit the prototype land price per square metre for each barangay.
- Buy land using the player's PHP treasury.
- Borrow and repay prototype loans from Philippine bank brands.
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

Land prices, bank APRs, and daily promos are editable game-balancing
assumptions. They are not verified current property prices, actual bank
products, or financial advice. The prototype does not connect to banks, a
server, or other players.
