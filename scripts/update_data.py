import csv, io, json, re, time, unicodedata, urllib.parse, urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
START_DATE = "2026-01-01"

def fetch_url(url, headers=None, timeout=45, attempts=2):
    request = urllib.request.Request(
        url,
        headers=headers or {"User-Agent": "DR-Oil-Prices-App/1.0"}
    )
    last_error = None
    for attempt in range(1, attempts + 1):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return response.read()
        except Exception as error:
            last_error = error
            print(f"Request attempt {attempt}/{attempts} failed for {url}: {error}")
            if attempt < attempts:
                time.sleep(2 ** attempt)
    raise RuntimeError(f"Could not fetch {url} after {attempts} attempts: {last_error}")

def get_json(url):
    body = fetch_url(url, headers={
        "Accept": "application/json",
        "User-Agent": "DR-Oil-Prices-App/1.0"
    })
    return json.loads(body.decode("utf-8"))

def normalize(value):
    value = unicodedata.normalize("NFKD", str(value or ""))
    value = "".join(c for c in value if not unicodedata.combining(c))
    return re.sub(r"\\s+", " ", value.lower()).strip()

def get_wti_observations():
    # Try FRED's direct CSV download first, then its graph CSV endpoint.
    # The full series is small; filter locally so the download endpoint
    # does not need to process a date-range query.
    urls = [
        "https://fred.stlouisfed.org/series/DCOILWTICO/downloaddata/DCOILWTICO.csv",
        "https://fred.stlouisfed.org/graph/fredgraph.csv?id=DCOILWTICO&cosd=" + START_DATE,
    ]
    errors = []
    for url in urls:
        try:
            csv_text = fetch_url(url, timeout=45, attempts=2).decode("utf-8-sig")
            reader = csv.DictReader(io.StringIO(csv_text))
            rows = []
            for row in reader:
                day = row.get("observation_date") or row.get("DATE")
                value = row.get("DCOILWTICO")
                if day and day >= START_DATE and value not in ("", ".", None):
                    rows.append({"date": day, "price": float(value)})
            if rows:
                return rows
            errors.append(f"{url}: no observations found")
        except Exception as error:
            errors.append(f"{url}: {error}")
            print(f"WTI source failed: {error}")
    raise RuntimeError("Could not retrieve WTI data from FRED. " + " | ".join(errors))

# Fetch and validate both sources before writing either file. This prevents
# a failed source request from leaving the repository with a partial update.
oil_rows = get_wti_observations()

api_url = "https://api.digital.gob.do/v1/fuels?" + urllib.parse.urlencode({"since": START_DATE})
payload = get_json(api_url)
if payload.get("valid") is not True or not isinstance(payload.get("data"), list):
    raise RuntimeError("MICM government API returned an unexpected response; existing data was preserved.")

fuel_map = {
    "premium": {"gasolina premium"},
    "regular": {"gasolina regular"},
    "diesel": {"gasoil optimo"},
    "diesel_regular": {"gasoil regular"},
}
fuels = {key: [] for key in fuel_map}
for item in payload["data"]:
    name = normalize(item.get("name"))
    day = str(item.get("date", ""))[:10]
    if not day or day < START_DATE:
        continue
    matched = next((key for key, aliases in fuel_map.items() if name in aliases), None)
    if not matched:
        continue
    try:
        price = float(item["price"])
    except (KeyError, TypeError, ValueError):
        continue
    fuels[matched].append({
        "date": day,
        "price": price,
        "name": item.get("name"),
        "code": item.get("code")
    })

for key in fuels:
    fuels[key].sort(key=lambda x: x["date"])
recognized = sum(len(items) for items in fuels.values())
if recognized == 0:
    raise RuntimeError("MICM API returned no recognized fuel records since 2026-01-01; existing data was preserved.")

now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
oil_output = {
    "source": "FRED DCOILWTICO",
    "updated_at": now,
    "observations": oil_rows
}
fuel_output = {
    "source": "MICM via Dominican Government DO Fuel Prices API",
    "source_url": "https://api.digital.gob.do/v1/fuels",
    "updated_at": now,
    "api_updated_at": (payload.get("meta") or {}).get("updatedAt"),
    "fuels": fuels
}

(ROOT / "data" / "oil.json").write_text(
    json.dumps(oil_output, ensure_ascii=False, indent=2) + "\\n", encoding="utf-8"
)
(ROOT / "data" / "fuel.json").write_text(
    json.dumps(fuel_output, ensure_ascii=False, indent=2) + "\\n", encoding="utf-8"
)
print(f"Saved {len(oil_rows)} WTI observations and {recognized} MICM fuel observations.")
for key, values in fuels.items():
    print(f"  {key}: {len(values)}")
