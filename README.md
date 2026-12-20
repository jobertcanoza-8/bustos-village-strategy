# Bustos Village Strategy

A lightweight browser strategy game set in Bustos, Bulacan. It displays the
municipality's 14 barangay boundaries and simulates land purchases, village
building, resident growth, daily production, and level-based borrowing.

## Download and set up

You need Git (if cloning) and Python 3. No Python packages need to be
installed.

To download with Git, open a terminal and run:

```sh
git clone https://github.com/jobertcanoza-8/bustos-village-strategy.git
cd bustos-village-strategy
```

Run those commands from a folder where you can create files, such as your
Downloads folder. Do not run `git clone` from `C:\Windows\system32`; Windows
does not allow normal users to create the project folder there. If using
PowerShell, the automatic block below works from any directory.

In Windows PowerShell, paste this block from any directory. It downloads the
project ZIP into your user folder if the game is not already there, then
launches it. Git is not required:

```powershell
$ErrorActionPreference = 'Stop'
$projectPath = Join-Path $HOME 'bustos-village-strategy'
$managerPath = Join-Path $projectPath 'tools\manage_game.py'

if (-not (Test-Path $managerPath)) {
    if (Test-Path $projectPath) {
        throw "The folder $projectPath exists but is not a game folder. Rename it, then run this block again."
    }

    $zipPath = Join-Path $env:TEMP 'bustos-village-strategy-main.zip'
    Invoke-WebRequest `
        -Uri 'https://github.com/jobertcanoza-8/bustos-village-strategy/archive/refs/heads/main.zip' `
        -OutFile $zipPath
    Expand-Archive -LiteralPath $zipPath -DestinationPath $env:TEMP -Force
    Move-Item `
        -LiteralPath (Join-Path $env:TEMP 'bustos-village-strategy-main') `
        -Destination $projectPath
    Remove-Item -LiteralPath $zipPath -Force
}

Set-Location $projectPath
$env:PYTHONUTF8 = '1'
py -3 tools/manage_game.py
if ($LASTEXITCODE -ne 0) {
    throw "The game manager exited with code $LASTEXITCODE."
}
```

This requires Python 3 and an internet connection for the initial download.
On later runs, paste the same block again to launch the existing copy.

Alternatively, visit the
[GitHub repository](https://github.com/jobertcanoza-8/bustos-village-strategy),
choose **Code → Download ZIP**, and extract the ZIP file. Open a terminal in
the extracted `bustos-village-strategy` project folder before running the
commands below.

## Run the game

From the project directory, start the game manager:

```sh
python3 tools/manage_game.py
```

It prepares the map files if needed, rebuilds `index.html`, and starts a local
server at [http://localhost:8000](http://localhost:8000). Open that address in
a modern browser. Keep the terminal running while you play; press `Ctrl+C`
there to stop the server.

The boundary GeoJSON is bundled with the project. The road GeoJSON is bundled
too, and is downloaded automatically from OpenStreetMap if it is missing. To
fetch a fresh road extract and rebuild the game, run:

```sh
python3 tools/manage_game.py --refresh-roads
```

To only prepare the files and rebuild the page without starting the server,
run `python3 tools/manage_game.py --no-server`. Satellite imagery comes from
Esri's World Imagery service and requires an internet connection; the game and
boundary map remain usable if the imagery is unavailable.

## Start playing

1. The game opens at your starter village in Bonga Mayor, with a home, farm,
   starter land, resources, and ₱1,500,000.
2. Click a plot on the map to inspect it. Green plots are yours; click an
   unowned plot to preview it.
3. To claim a plot, set its game land area and click **Buy next plot**. Choose
   a building in the panel and click **Build**.
4. Click **Back to village** to return to the barangay map. Click **End day**
   to collect production and advance village growth.

Your progress is saved in this browser. The plot map and inside-lot view are
illustrative game graphics, not actual property surveys or photographs.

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
- View OpenStreetMap road lines over the satellite imagery using the same map
  projection; roads are shared infrastructure, not owned land.
- Click any game plot to open its inside-lot view. The displayed plot footprint
  scales with its recorded square metres; return with **Back to village**.
- Drag to pan, use the wheel or zoom buttons, and reset the map view.
- View approximate boundary area in square metres.
- Edit the prototype land price per square metre for each barangay.
- Start with ₱1,500,000 and borrow up to the current level's outstanding-credit
  cap (₱1,500,000 at level 1); repaying loans frees credit.
- Borrow and repay prototype loans from fictionalized Philippine bank brands.
- Daily promo APRs and daily interest accrual are simulated locally in the
  browser; loans retain their APR from the day they were taken.
- Game state is saved in browser local storage.

## Core game rules

- Each land purchase claims the selected virtual plot and records its entered
  square metres. Plot footprints scale with the recorded area so larger
  purchases appear larger. Road geometry is a separate OSM layer;
  roads are shared and never included in owned land or building area.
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
`data/bustos_barangays.geojson`; the packaged OSM road extract is
`data/bustos_roads.geojson`. For normal setup and launch, use
`python3 tools/manage_game.py`.

## Data and economy notes

Barangay areas are calculated from the supplied GeoJSON polygons using an
equal-area projection. They are GIS estimates, not cadastral survey areas.
Boundaries and the road extract in `data/bustos_roads.geojson` are
OpenStreetMap-derived; attribution is included in the map. Road geometry is
for visual alignment and is not an official road survey. OpenStreetMap data is
available under the Open Database License (ODbL).

Land prices, bank APRs, promotions, credit tiers, game plots, and resident
markers and the inside-lot scene are illustrative game content. The plot grid
is not cadastral data, and
the simulated NPCs are not real residents or a complete resident registry.
Nothing is verified current property information, an actual bank product, or
financial advice. The prototype does not connect to banks, a server, or other
players.
