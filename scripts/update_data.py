import csv
import io
import json
import re
import time
import unicodedata
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
START_DATE = "2026-01-01"
OIL_FILE = ROOT / "data" / "oil.json"
FUEL_FILE = ROOT / "data" / "fuel.json"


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


def load_existing(path, default):
    try:
        with path.open("r", encoding="utf-8") as file:
            return json.load(file)
    except FileNotFoundError:
        print(f"WARNING: {path.name} does not exist; using an empty data structure.")
    except (OSError, json.JSONDecodeError) as error:
        print(f"WARNING: Could not read {path.name}: {error}; using an empty data structure.")
    return default


def save_json(path, payload):
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8"
    )


def normalize(value):
    value = unicodedata.normalize("NFKD", str(value or ""))
    value = "".join(c for c in value if not unicodedata.combining(c))
    return re.sub(r"\\s+", " ", value.lower()).strip()


def get_wti_observations():
    # These are two delivery formats from the same provider, not independent
    # providers. Keep both as endpoint fallbacks, but do not block deployment.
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
            print(f"WARNING: WTI source failed: {error}")
    raise RuntimeError("Could not retrieve WTI data. " + " | ".join(errors))


def get_micm_fuels():
    api_url = "https://api.digital.gob.do/v1/fuels?" + urllib.parse.urlencode(
        {"since": START_DATE}
    )
    payload = json.loads(fetch_url(
        api_url,
        headers={
            "Accept": "application/json",
            "User-Agent": "DR-Oil-Prices-App/1.0"
        },
        timeout=45,
        attempts=2
    ).decode("utf-8"))

    if payload.get("valid") is not True or not isinstance(payload.get("data"), list):
        raise RuntimeError("MICM government API returned an unexpected response.")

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
        matched = next(
            (key for key, aliases in fuel_map.items() if name in aliases),
            None
        )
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

    for values in fuels.values():
        values.sort(key=lambda item: item["date"])

    recognized = sum(len(values) for values in fuels.values())
    if recognized == 0:
        raise RuntimeError(
            "MICM API returned no recognized fuel records since 2026-01-01."
        )

    return {
        "source": "MICM via Dominican Government DO Fuel Prices API",
        "source_url": "https://api.digital.gob.do/v1/fuels",
        "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "api_updated_at": (payload.get("meta") or {}).get("updatedAt"),
        "fuels": fuels
    }, recognized


def main():
    # Load current data first. A temporary upstream outage must never erase
    # previously collected observations or prevent the static site deploying.
    oil_output = load_existing(OIL_FILE, {
        "source": "FRED DCOILWTICO",
        "updated_at": None,
        "observations": []
    })
    fuel_output = load_existing(FUEL_FILE, {
        "source": "MICM via Dominican Government DO Fuel Prices API",
        "updated_at": None,
        "fuels": {}
    })

    updated_any = False

    try:
        oil_rows = get_wti_observations()
        oil_output = {
            "source": "FRED DCOILWTICO",
            "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
            "observations": oil_rows
        }
        save_json(OIL_FILE, oil_output)
        updated_any = True
        print(f"Updated WTI data: {len(oil_rows)} observations.")
    except Exception as error:
        print(f"WARNING: WTI update skipped; keeping the last saved data. Reason: {error}")

    try:
        fuel_output, recognized = get_micm_fuels()
        save_json(FUEL_FILE, fuel_output)
        updated_any = True
        print(f"Updated MICM fuel data: {recognized} observations.")
        for key, values in fuel_output["fuels"].items():
            print(f"  {key}: {len(values)}")
    except Exception as error:
        print(f"WARNING: MICM update skipped; keeping the last saved data. Reason: {error}")

    if not updated_any:
        print(
            "WARNING: Neither external source could be refreshed. "
            "Existing JSON data was preserved; continuing so GitHub Pages can deploy."
        )


if __name__ == "__main__":
    main()
