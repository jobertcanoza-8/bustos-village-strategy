import html
import json
import math
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "data" / "bustos_barangays.geojson"
OUTPUT = ROOT / "index.html"
AUTHALIC_RADIUS_M = 6_371_007.1809
VIEW_WIDTH = 1100
VIEW_HEIGHT = 760
PADDING = 36

COLORS = [
    "#d8e9dc", "#e8e2c7", "#d8e6ec", "#ead9d6", "#e1dcec",
    "#dfe7cc", "#ecdeda", "#d5e6e1", "#e6dfc7", "#dfd8e6",
    "#dce9cf", "#e9dfd0", "#d3e2e8", "#e7dce0",
]

# Illustrative prototype values only; not verified property-market quotes.
GAME_PRICE_PHP_PER_SQM = {
    "Poblacion": 6000,
    "Malamig": 4000,
    "Bonga Mayor": 3000,
    "Bonga Menor": 2500,
    "San Pedro": 2500,
    "Catacte": 2000,
    "Tibagan": 2000,
    "Tanawan": 1500,
    "Talampas": 1500,
    "Cambaog": 1500,
    "Buisan": 1500,
    "Liciada": 1500,
    "Camachilihan": 1200,
    "Malawak": 1200,
}


def polygons_for(geometry):
    if geometry["type"] == "Polygon":
        return [geometry["coordinates"]]
    if geometry["type"] == "MultiPolygon":
        return geometry["coordinates"]
    raise ValueError(f"Unsupported geometry type: {geometry['type']}")


def all_rings(geometry):
    return [ring for polygon in polygons_for(geometry) for ring in polygon]


def project_factory(features):
    coordinates = [
        point
        for feature in features
        for ring in all_rings(feature["geometry"])
        for point in ring
    ]
    latitude0 = math.radians(sum(point[1] for point in coordinates) / len(coordinates))
    longitude0 = math.radians(sum(point[0] for point in coordinates) / len(coordinates))

    def project(longitude, latitude):
        phi = math.radians(latitude)
        delta_lambda = math.radians(longitude) - longitude0
        denominator = (
            1
            + math.sin(latitude0) * math.sin(phi)
            + math.cos(latitude0) * math.cos(phi) * math.cos(delta_lambda)
        )
        factor = math.sqrt(2 / denominator)
        return (
            AUTHALIC_RADIUS_M
            * factor
            * math.cos(phi)
            * math.sin(delta_lambda),
            AUTHALIC_RADIUS_M
            * factor
            * (
                math.cos(latitude0) * math.sin(phi)
                - math.sin(latitude0) * math.cos(phi) * math.cos(delta_lambda)
            ),
        )

    return project


def polygon_area_m2(polygon, project):
    def ring_area(ring):
        points = [project(*coordinate) for coordinate in ring]
        area_twice = sum(
            points[index][0] * points[(index + 1) % len(points)][1]
            - points[(index + 1) % len(points)][0] * points[index][1]
            for index in range(len(points))
        )
        return abs(area_twice) / 2

    return max(0, ring_area(polygon[0]) - sum(ring_area(ring) for ring in polygon[1:]))


def feature_area_m2(geometry, project):
    return sum(
        polygon_area_m2(polygon, project)
        for polygon in polygons_for(geometry)
    )


def screen_projector(features):
    coordinates = [
        point
        for feature in features
        for ring in all_rings(feature["geometry"])
        for point in ring
    ]
    latitude0 = math.radians(sum(point[1] for point in coordinates) / len(coordinates))
    longitude_scale = math.cos(latitude0)
    x_values = [point[0] * longitude_scale for point in coordinates]
    y_values = [point[1] for point in coordinates]
    min_x, max_x = min(x_values), max(x_values)
    min_y, max_y = min(y_values), max(y_values)
    scale = min(
        (VIEW_WIDTH - 2 * PADDING) / (max_x - min_x),
        (VIEW_HEIGHT - 2 * PADDING) / (max_y - min_y),
    )
    offset_x = (VIEW_WIDTH - (max_x - min_x) * scale) / 2
    offset_y = (VIEW_HEIGHT - (max_y - min_y) * scale) / 2

    def project(longitude, latitude):
        return (
            offset_x + (longitude * longitude_scale - min_x) * scale,
            offset_y + (max_y - latitude) * scale,
        )

    return project


def svg_path(geometry, project):
    paths = []
    for ring in all_rings(geometry):
        points = [project(*coordinate) for coordinate in ring]
        if points:
            paths.append(
                "M "
                + " L ".join(f"{x:.2f},{y:.2f}" for x, y in points)
                + " Z"
            )
    return " ".join(paths)


def ring_centroid(ring):
    area_twice = center_x = center_y = 0.0
    for first, second in zip(ring, ring[1:] + ring[:1]):
        cross = first[0] * second[1] - second[0] * first[1]
        area_twice += cross
        center_x += (first[0] + second[0]) * cross
        center_y += (first[1] + second[1]) * cross
    if abs(area_twice) < 1e-12:
        return (
            sum(point[0] for point in ring) / len(ring),
            sum(point[1] for point in ring) / len(ring),
        )
    return center_x / (3 * area_twice), center_y / (3 * area_twice)


def point_in_ring(point, ring):
    x, y = point
    inside = False
    previous = len(ring) - 1
    for index, (current_x, current_y) in enumerate(ring):
        previous_x, previous_y = ring[previous]
        if (current_y > y) != (previous_y > y):
            crossing_x = (
                (previous_x - current_x) * (y - current_y)
                / (previous_y - current_y)
                + current_x
            )
            if x < crossing_x:
                inside = not inside
        previous = index
    return inside


def label_coordinate(feature):
    geometry = feature["geometry"]
    ring = (
        geometry["coordinates"][0]
        if geometry["type"] == "Polygon"
        else geometry["coordinates"][0][0]
    )
    center = ring_centroid(ring)
    if point_in_ring(center, ring):
        return center
    longitudes = [point[0] for point in ring]
    latitudes = [point[1] for point in ring]
    candidates = []
    for y_step in range(1, 21):
        for x_step in range(1, 21):
            candidate = (
                min(longitudes)
                + (max(longitudes) - min(longitudes)) * x_step / 21,
                min(latitudes)
                + (max(latitudes) - min(latitudes)) * y_step / 21,
            )
            if point_in_ring(candidate, ring):
                distance = (
                    (candidate[0] - center[0]) ** 2
                    + (candidate[1] - center[1]) ** 2
                )
                candidates.append((distance, candidate))
    return min(candidates)[1] if candidates else center


def build():
    geojson = json.loads(SOURCE.read_text())
    features = geojson["features"]
    project_area = project_factory(features)
    project_screen = screen_projector(features)

    svg_elements = []
    sidebar_buttons = []
    territory_data = []
    for index, feature in enumerate(features):
        name = feature["properties"]["name"]
        escaped_name = html.escape(name, quote=True)
        area_sqm = round(feature_area_m2(feature["geometry"], project_area))
        price = GAME_PRICE_PHP_PER_SQM.get(name, 1500)
        svg_elements.append(
            f'<path class="territory" data-name="{escaped_name}" '
            f'fill="{COLORS[index % len(COLORS)]}" '
            f'd="{svg_path(feature["geometry"], project_screen)}">'
            f"<title>{escaped_name}</title></path>"
        )
        label_x, label_y = project_screen(*label_coordinate(feature))
        svg_elements.append(
            f'<text class="label" x="{label_x:.2f}" y="{label_y:.2f}" '
            f'aria-hidden="true">{escaped_name}</text>'
        )
        sidebar_buttons.append(
            f'<button class="barangay" data-name="{escaped_name}">'
            f"{escaped_name}</button>"
        )
        territory_data.append(
            {
                "name": name,
                "areaSqm": area_sqm,
                "pricePerSqm": price,
            }
        )

    data_script = json.dumps(territory_data, ensure_ascii=False)
    page = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Bustos Land Economy Preview</title>
<style>
:root{{color-scheme:light;--ink:#17243a;--muted:#65748b;--accent:#db3152;--paper:#f6f7f3;--line:#d8dfdf}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--paper);font:15px/1.45 system-ui,-apple-system,"Segoe UI",sans-serif;color:var(--ink)}}
header{{padding:22px clamp(18px,4vw,48px);background:#fff;border-bottom:1px solid var(--line)}}h1{{font-size:clamp(22px,3vw,32px);margin:0 0 4px}}header p{{margin:0;color:var(--muted)}}
main{{display:grid;grid-template-columns:minmax(0,1fr) 360px;gap:18px;padding:18px clamp(14px,3vw,36px);max-width:1700px;margin:auto}}
.map-card,.panel{{background:white;border:1px solid var(--line);border-radius:16px;box-shadow:0 4px 18px #17243a0a}}
.map-card{{min-height:450px;display:grid;place-items:center;overflow:hidden;padding:12px}}svg{{display:block;width:100%;height:auto;max-height:calc(100vh - 180px);min-height:420px}}
.territory{{stroke:#dd3452;stroke-width:1.55;vector-effect:non-scaling-stroke;cursor:pointer;transition:fill .15s,filter .15s}}.territory:hover{{filter:brightness(.96);stroke-width:2.6}}.territory.selected{{fill:#f4bdc8;stroke:#ad1737;stroke-width:3}}
.label{{font:600 13px system-ui,sans-serif;text-anchor:middle;dominant-baseline:middle;fill:#202b3d;paint-order:stroke;stroke:#fff;stroke-width:4px;stroke-linejoin:round;pointer-events:none}}
.panel{{padding:17px;align-self:start;max-height:calc(100vh - 32px);overflow:auto}}.eyebrow{{font-size:11px;letter-spacing:.08em;text-transform:uppercase;color:var(--muted);font-weight:750;margin:14px 0 7px}}
h2{{font-size:21px;margin:2px 0 6px}}.muted{{color:var(--muted)}}.money{{font-weight:750;font-size:19px}}.stats{{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin:10px 0}}.stat{{padding:10px;border-radius:10px;background:#f5f7f7}}.stat small{{display:block;color:var(--muted)}}.stat strong{{font-size:15px}}
input,select{{font:inherit;border:1px solid #cbd4db;border-radius:9px;padding:9px;width:100%;background:#fff;color:var(--ink)}}button{{font:inherit;cursor:pointer}}.action{{border:0;border-radius:9px;background:var(--ink);color:#fff;padding:10px 12px;font-weight:650;width:100%;margin-top:7px}}.action.secondary{{background:#e8edf1;color:var(--ink)}}.inline{{display:grid;grid-template-columns:1fr auto;gap:7px;align-items:end}}.bank{{padding:10px 0;border-top:1px solid var(--line)}}.bank-title{{display:flex;justify-content:space-between;font-weight:700;margin-bottom:5px}}.bank-title small{{font-weight:500;color:var(--muted)}}.barangay-list{{display:grid;grid-template-columns:1fr 1fr;gap:6px;margin-top:8px}}.barangay{{border:1px solid var(--line);background:#fff;border-radius:8px;padding:7px;text-align:left;color:var(--ink)}}.barangay:hover,.barangay.selected{{border-color:var(--accent);background:#fff2f4}}
.notice{{padding:10px;background:#fff7e2;border:1px solid #f1dfab;border-radius:10px;color:#604c1d;font-size:12px;margin:10px 0}}.status{{font-size:13px;min-height:20px;margin-top:8px;color:#3b6654}}.section{{padding-top:12px;border-top:1px solid var(--line);margin-top:12px}}.loan-row{{font-size:12px;color:var(--muted);padding:4px 0}}footer{{max-width:1700px;margin:0 auto;padding:0 clamp(14px,3vw,36px) 20px;color:var(--muted);font-size:12px}}
@media(max-width:980px){{main{{grid-template-columns:1fr}}.panel{{order:2;max-height:none}}svg{{min-height:300px}}}}
</style></head>
<body><header><h1>Bustos, Bulacan</h1><p>Barangay land area and game economy preview · 14 territories</p></header>
<main>
<section class="map-card" aria-label="Interactive barangay map"><svg viewBox="0 0 {VIEW_WIDTH} {VIEW_HEIGHT}" role="img" aria-label="Barangay boundaries of Bustos, Bulacan">{''.join(svg_elements)}</svg></section>
<aside class="panel">
  <div class="eyebrow">Player treasury</div><div class="money" id="cash">₱0</div>
  <div class="muted" id="debt">Loans: ₱0</div>
  <div class="notice">Prototype assumptions only: land prices and all bank rates/promotions below are fictional game values, not verified market quotes or real bank offers.</div>
  <div class="section"><div class="eyebrow">Selected barangay</div><h2 id="selectedName">Select a territory</h2>
    <div class="stats"><div class="stat"><small>Total boundary area</small><strong id="totalArea">—</strong></div><div class="stat"><small>Your land</small><strong id="ownedArea">0 sqm</strong></div></div>
    <div class="inline"><label class="muted" for="price">Game price / sqm</label><input id="price" type="number" min="1" step="100" aria-label="Game price per square metre in pesos"></div>
    <div class="inline" style="margin-top:8px"><label class="muted" for="buySqm">Buy area (sqm)</label><input id="buySqm" type="number" min="1" step="1" value="100" aria-label="Land area to purchase in square metres"></div>
    <button class="action" id="buyLand">Buy land</button><div class="status" id="status" role="status"></div>
  </div>
  <div class="section"><div class="eyebrow">Banks · today's game promo</div><div class="muted" style="font-size:12px">Borrowed balances accrue interest daily at the locked game APR. Promos apply to new loans only.</div><div id="banks"></div></div>
  <div class="section"><div class="eyebrow">Your loans</div><div id="loanList" class="muted">No loans</div>
    <label class="muted" for="repay" style="display:block;margin-top:8px">Repayment (PHP)</label><input id="repay" type="number" min="1" step="1000" placeholder="Amount to repay">
    <button class="action secondary" id="repayLoan">Repay loans</button>
  </div>
  <div class="section"><div class="eyebrow">Barangays · 14</div><div class="barangay-list">{''.join(sidebar_buttons)}</div></div>
</aside></main>
<footer>Areas are GIS estimates calculated from the supplied OSM-derived boundary polygons using an equal-area projection; they are not cadastral survey measurements. Map data: © OpenStreetMap contributors, ODbL. Values persist in this browser only.</footer>
<script>
const barangays={data_script};
const banks=[
  {{name:'BPI',baseApr:.085}},{{name:'BDO',baseApr:.09}},
  {{name:'Metrobank',baseApr:.0925}},{{name:'LandBank',baseApr:.08}},
  {{name:'PNB',baseApr:.09}}
];
const storageKey='bustos-land-economy-v1';
const money=new Intl.NumberFormat('en-PH',{{style:'currency',currency:'PHP',maximumFractionDigits:0}});
const number=new Intl.NumberFormat('en-PH',{{maximumFractionDigits:0}});
const day=Math.floor(Date.now()/86400000);
let state;
try{{state=JSON.parse(localStorage.getItem(storageKey))||{{cash:0,holdings:{{}},loans:[],prices:{{}},lastDay:day}};}}
catch(error){{state={{cash:0,holdings:{{}},loans:[],prices:{{}},lastDay:day}};}}
if(!Number.isFinite(state.cash))state.cash=0;
if(!state.holdings)state.holdings={{}};
if(!Array.isArray(state.loans))state.loans=[];
if(!state.prices)state.prices={{}};
if(!Number.isFinite(state.lastDay))state.lastDay=day;
function save(){{localStorage.setItem(storageKey,JSON.stringify(state));}}
function accrueInterest(){{
  const days=Math.max(0,day-state.lastDay);
  if(days){{state.loans.forEach(loan=>{{loan.balance*=Math.pow(1+loan.apr/365,days);}});state.lastDay=day;save();}}
}}
accrueInterest();
let selected=null;
function promoRate(bank,index){{
  const seed=Math.abs(Math.sin((day+1)*(index+3)*12.9898)*43758.5453)%1;
  const discount=.002+seed*.008;
  return {{apr:Math.max(.04,bank.baseApr-discount),discount}};
}}
function updateEconomy(){{
  document.getElementById('cash').textContent=money.format(state.cash);
  const totalDebt=state.loans.reduce((sum,loan)=>sum+loan.balance,0);
  document.getElementById('debt').textContent='Loans: '+money.format(totalDebt);
  document.getElementById('loanList').innerHTML=state.loans.length
    ?state.loans.map(loan=>'<div class="loan-row">'+loan.bank+' · '+(loan.apr*100).toFixed(2)+'% game APR · '+money.format(loan.balance)+'</div>').join('')
    :'No loans';
  document.querySelectorAll('.bank').forEach((row,index)=>{{
    const bank=banks[index],offer=promoRate(bank,index);
    row.querySelector('.apr').textContent=(offer.apr*100).toFixed(2)+'% APR';
    row.dataset.apr=offer.apr;
    row.querySelector('.promo').textContent='Today: '+(offer.discount*100).toFixed(2)+' percentage-point promo';
  }});
  if(selected)showBarangay(selected);
}}
function showBarangay(name){{
  selected=name;
  const item=barangays.find(b=>b.name===name);
  const owned=state.holdings[name]||0;
  const price=Number(state.prices[name]??item.pricePerSqm);
  document.getElementById('selectedName').textContent=name;
  document.getElementById('totalArea').textContent=number.format(item.areaSqm)+' sqm';
  document.getElementById('ownedArea').textContent=number.format(owned)+' sqm';
  document.getElementById('price').value=price;
  document.querySelectorAll('.territory,.barangay').forEach(element=>element.classList.toggle('selected',element.dataset.name===name));
}}
document.querySelectorAll('.territory').forEach(path=>path.addEventListener('click',()=>showBarangay(path.dataset.name)));
document.querySelectorAll('.barangay').forEach(button=>button.addEventListener('click',()=>showBarangay(button.dataset.name)));
const banksNode=document.getElementById('banks');
banks.forEach((bank,index)=>{{
  const offer=promoRate(bank,index);
  const row=document.createElement('div');row.className='bank';row.dataset.apr=offer.apr;
  row.innerHTML='<div class="bank-title"><span>'+bank.name+'</span><small class="apr"></small></div><div class="loan-row promo"></div><div class="inline"><input type="number" min="1" step="10000" value="100000" aria-label="Loan amount from '+bank.name+' in PHP"><button class="action" type="button">Borrow</button></div>';
  row.querySelector('button').addEventListener('click',()=>{{
    const amount=Number(row.querySelector('input').value);
    if(!Number.isFinite(amount)||amount<=0){{setStatus('Enter a loan amount greater than zero.');return;}}
    state.cash+=amount;state.loans.push({{bank:bank.name,principal:amount,balance:amount,apr:Number(row.dataset.apr),openedDay:day}});
    save();setStatus('Borrowed '+money.format(amount)+' from '+bank.name+'. Game APR locked for this loan.');updateEconomy();
  }});
  banksNode.appendChild(row);
}});
function setStatus(message){{document.getElementById('status').textContent=message;}}
document.getElementById('price').addEventListener('change',event=>{{
  if(!selected)return;
  const value=Number(event.target.value);
  if(!Number.isFinite(value)||value<=0){{setStatus('Price must be greater than zero.');return;}}
  state.prices[selected]=Math.round(value);save();setStatus('Game land price updated for '+selected+'.');
}});
document.getElementById('buyLand').addEventListener('click',()=>{{
  if(!selected){{setStatus('Select a barangay first.');return;}}
  const item=barangays.find(b=>b.name===selected),sqm=Number(document.getElementById('buySqm').value);
  const owned=state.holdings[selected]||0,available=item.areaSqm-owned;
  const price=Number(state.prices[selected]??item.pricePerSqm);
  if(!Number.isInteger(sqm)||sqm<=0){{setStatus('Enter a whole number of square metres.');return;}}
  if(sqm>available){{setStatus('Only '+number.format(available)+' sqm remain in this barangay.');return;}}
  const cost=sqm*price;
  if(cost>state.cash){{setStatus('Not enough cash: land costs '+money.format(cost)+'. Borrow first.');return;}}
  state.cash-=cost;state.holdings[selected]=owned+sqm;save();
  setStatus('Purchased '+number.format(sqm)+' sqm for '+money.format(cost)+'.');updateEconomy();
}});
document.getElementById('repayLoan').addEventListener('click',()=>{{
  let amount=Number(document.getElementById('repay').value);
  if(!Number.isFinite(amount)||amount<=0){{setStatus('Enter a repayment amount greater than zero.');return;}}
  if(amount>state.cash){{setStatus('You do not have enough cash to make that repayment.');return;}}
  const debt=state.loans.reduce((sum,loan)=>sum+loan.balance,0);
  if(!debt){{setStatus('There are no loans to repay.');return;}}
  amount=Math.min(amount,debt);state.cash-=amount;
  state.loans.sort((a,b)=>a.openedDay-b.openedDay);
  for(const loan of state.loans){{
    const payment=Math.min(amount,loan.balance);loan.balance-=payment;amount-=payment;
    if(amount<=0)break;
  }}
  state.loans=state.loans.filter(loan=>loan.balance>.005);
  document.getElementById('repay').value='';
  save();setStatus('Repayment applied to your oldest loan first.');updateEconomy();
}});
updateEconomy();
</script></body></html>"""
    OUTPUT.write_text(page)
    print(f"Created {OUTPUT} ({OUTPUT.stat().st_size} bytes)")
    for feature in sorted(features, key=lambda item: item["properties"]["name"]):
        name = feature["properties"]["name"]
        area = round(feature_area_m2(feature["geometry"], project_area))
        print(f"{name}: {area:,} sqm")


if __name__ == "__main__":
    build()
