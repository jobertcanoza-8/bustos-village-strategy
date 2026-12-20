# Bustos Village Strategy

A lightweight browser strategy game set in Bustos, Bulacan. It displays the
municipality's 14 barangay boundaries and simulates land purchases, village
building, autonomous NPC settlements, real-time production, and level-based
borrowing.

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

### Update an older Windows copy

If the game still shows **End day** or the old scrolling layout, stop its
server with `Ctrl+C`; PowerShell is launching an older project folder. Run this
block to keep a backup, download a fresh copy, and start the updated game:

```powershell
$ErrorActionPreference = 'Stop'
$projectPath = Join-Path $HOME 'bustos-village-strategy'
$backupPath = Join-Path $HOME ("bustos-village-strategy-backup-" + (Get-Date -Format 'yyyyMMdd-HHmmss'))
if (Test-Path $projectPath) {
    Move-Item -LiteralPath $projectPath -Destination $backupPath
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

Set-Location $projectPath
$env:PYTHONUTF8 = '1'
py -3 tools/manage_game.py
```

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
2. Select the **Land** tab to choose a barangay and claim a plot. NPC village
   plots are reserved; each plot has an access link to a mapped road.
3. Choose an owned plot on the map, then use the **Build** tab to construct a
   building. NPC village plots show their level, population, and upgrades when
   selected.
4. Production, loan interest, and NPC village growth advance automatically
   using your computer's local date and time. No **End day** button is needed.
5. Use the tabs to switch between Village, Land, Build, Finance, and Barangays.
   The page stays within the window; on narrow screens, use the **Map** and
   **Game sections** buttons to switch views.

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
- See five autonomous NPC villages in every barangay. Their plots are reserved
  for them; each settlement earns resources, grows its population, and upgrades
  its buildings at local midnight, including while the game is closed.
- Construct houses, farms, markets, and lumber yards on owned land.
- Automatically collect market income, produce food and wood, and accrue
  interest as real local dates pass.
- Earn experience from land purchases and buildings to level up.
- View OpenStreetMap road lines over the satellite imagery using the same map
  projection. Every illustrative plot has an access link to a mapped road;
  plots with one nearby mapped road appear larger. NPC village icons are shown
  on their reserved plots in the barangay map. Roads are shared infrastructure,
  not owned land.
- Use the Village, Land, Build, Finance, and Barangays tabs instead of scrolling
  the full page. The map and game sections can be switched on narrow screens.
- Click any game plot to open its inside-lot view. The displayed plot footprint
  scales with its recorded square metres; return with **Back to village**.
- Drag to pan, use the wheel or zoom buttons, and reset the map view.
- View approximate boundary area in square metres.
- Edit the prototype land price per square metre for each barangay.
- Start with ₱1,500,000 and borrow up to the current level's outstanding-credit
  cap (₱1,500,000 at level 1); repaying loans frees credit.
- Borrow and repay prototype loans from fictionalized Philippine bank brands.
- Daily promo APRs and elapsed-time interest are simulated locally in the
  browser; loans retain their APR from the day they were taken.
- Game state is saved in browser local storage.

## Core game rules

- Each land purchase claims the selected virtual plot and records its entered
  square metres. Plot footprints scale with the recorded area and nearby road
  options; each has an illustrative access connector to its nearest OSM road.
  These access links are game graphics, not actual property frontages. Roads
  are shared infrastructure and never included in owned land or building area.
- Five NPC villages occupy reserved plots in each barangay. They have separate
  treasuries, resources, populations, and levels; each local day they earn
  resources, grow, and upgrade when they can afford the next level. They
  continue progressing across time while the browser is closed.
- A house costs ₱100,000, 30 wood, and 100 sqm, and adds four villagers. A farm
  costs ₱180,000, 20 wood, and 250 sqm, and produces 15 food per day. A market
  costs ₱260,000, 35 wood, and 150 sqm, and earns ₱12,000 per day. A lumber
  yard costs ₱150,000, 25 wood, and 200 sqm, and produces 20 wood per day.
- At each local midnight the game consumes one food per villager, collects
  market income, and applies farm/lumber production. Loan interest accrues
  continuously from actual elapsed time.
- Land purchases award 25 XP and buildings award 30 XP. Level thresholds are
  0, 100, 250, 450, and 700 XP; borrowing caps are ₱1.5M, ₱3M, ₱5M, ₱8M, and
  ₱12M respectively. The cap applies to combined outstanding loans.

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

Land prices, bank APRs, promotions, credit tiers, plot-road access links, and
NPC village locations and economies are illustrative game content. The plot
grid is not cadastral data, and NPC villages are not real settlements or a
resident registry.
Nothing is verified current property information, an actual bank product, or
financial advice. The prototype does not connect to banks, a server, or other
players.
