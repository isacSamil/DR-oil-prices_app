import csv
import io
import json
import re
import time
import unicodedata
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
START_DATE = "2026-01-01"
OIL_FILE = ROOT / "data" / "oil.json"
FUEL_FILE = ROOT / "data" / "fuel.json"
LOCAL_FUEL_CSV = ROOT / "data" / "micm_fuel_prices_2026.csv"
MICM_DATASET_API = (
    "https://datos.gov.do/api/3/action/package_show"
    "?id=precios-de-los-combustibles"
)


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
    value = re.sub(r"[^a-z0-9]+", " ", value.lower())
    return re.sub(r"\s+", " ", value).strip()


FUEL_COLUMNS = {
    "premium": {"gasolina premium", "premium"},
    "regular": {"gasolina regular", "regular"},
    "diesel": {"gasoil optimo", "gasoil optimo rd", "diesel optimo"},
    "diesel_regular": {"gasoil regular", "diesel regular"},
}


def parse_price(value):
    raw = str(value or "").strip().replace("RD$", "").replace("$", "").strip()
    if not raw or raw in {"-", ".", "N/A", "n/a"}:
        return None
    # MICM spreadsheets normally use a decimal point. Handle a comma decimal
    # only when no decimal point is present.
    if "," in raw and "." not in raw:
        raw = raw.replace(",", ".")
    else:
        raw = raw.replace(",", "")
    try:
        return float(raw)
    except ValueError:
        return None


def parse_date(value):
    value = str(value or "").strip()
    if not value:
        return None

    # Weekly labels may contain a date range; use the first date.
    value = re.split(r"\s+(?:al|a)\s+|\s+-\s+", value, maxsplit=1, flags=re.IGNORECASE)[0]
    value = value.replace(".", "").strip()
    month_names = {
        "ene": "Jan", "enero": "January", "feb": "Feb", "febrero": "February",
        "mar": "Mar", "marzo": "March", "abr": "Apr", "abril": "April",
        "may": "May", "mayo": "May", "jun": "Jun", "junio": "June",
        "jul": "Jul", "julio": "July", "ago": "Aug", "agosto": "August",
        "sep": "Sep", "sept": "Sep", "septiembre": "September",
        "oct": "Oct", "octubre": "October", "nov": "Nov", "noviembre": "November",
        "dic": "Dec", "diciembre": "December"
    }
    lowered = value.lower()
    for spanish, english in month_names.items():
        lowered = re.sub(r"\b" + spanish + r"\b", english, lowered)
    value = lowered.title()
    formats = (
        "%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y", "%d-%m-%Y",
        "%d %B %Y", "%d %b %Y", "%Y/%m/%d"
    )
    for fmt in formats:
        try:
            return datetime.strptime(value, fmt).date().isoformat()
        except ValueError:
            pass
    match = re.search(r"\b(20\d{2}-\d{2}-\d{2})\b", value)
    return match.group(1) if match else None

def empty_fuels():
    return {key: [] for key in FUEL_COLUMNS}


def normalize_fuel_rows(rows, source, source_url):
    fuels = empty_fuels()
    for item in rows:
        name = normalize(item.get("name"))
        day = parse_date(item.get("date"))
        matched = next(
            (key for key, aliases in FUEL_COLUMNS.items() if name in aliases),
            None
        )
        price = parse_price(item.get("price"))
        if not matched or not day or day < START_DATE or price is None:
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
        raise RuntimeError("No recognized MICM fuel records since 2026-01-01.")

    return {
        "source": source,
        "source_url": source_url,
        "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "fuels": fuels
    }, recognized


def get_micm_api_fuels():
    # The API requires BOTH since and until for range queries. Its default
    # response is one weekly snapshot, so request each Saturday independently.
    start = datetime.strptime(START_DATE, "%Y-%m-%d").date()
    today = datetime.now(timezone.utc).date()
    first_saturday = start + timedelta(days=(5 - start.weekday()) % 7)
    last_saturday = today - timedelta(days=(today.weekday() - 5) % 7)

    rows = []
    current = first_saturday
    while current <= last_saturday:
        api_url = "https://api.digital.gob.do/v1/fuels?" + urllib.parse.urlencode(
            {"date": current.isoformat()}
        )
        payload = json.loads(fetch_url(
            api_url,
            headers={"Accept": "application/json", "User-Agent": "DR-Oil-Prices-App/1.0"},
            timeout=20,
            attempts=2
        ).decode("utf-8"))
        if payload.get("valid") is not True or not isinstance(payload.get("data"), list):
            raise RuntimeError(f"MICM API returned an unexpected response for {current}.")
        rows.extend(payload["data"])
        current += timedelta(days=7)

    result, count = normalize_fuel_rows(
        rows,
        "MICM via Dominican Government DO Fuel Prices API",
        "https://api.digital.gob.do/v1/fuels (weekly date queries)"
    )
    result["api_updated_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    return result, count

def get_micm_spreadsheet_fuels():
    # Use the normalized snapshot imported from MICM's official ODS workbook.
    # Refresh this CSV manually when a newer official spreadsheet is published.
    if not LOCAL_FUEL_CSV.exists():
        raise RuntimeError(f"Local MICM spreadsheet snapshot not found: {LOCAL_FUEL_CSV}")

    rows = []
    with LOCAL_FUEL_CSV.open("r", encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        required = {"date", "premium", "regular", "diesel", "diesel_regular"}
        if not reader.fieldnames or not required.issubset(set(reader.fieldnames)):
            raise RuntimeError(
                "Local MICM CSV is missing required columns: "
                + ", ".join(sorted(required))
            )

        display_names = {
            "premium": "Gasolina Premium",
            "regular": "Gasolina Regular",
            "diesel": "Gasoil Óptimo",
            "diesel_regular": "Gasoil Regular",
        }
        for record in reader:
            day = parse_date(record.get("date"))
            if not day or day < START_DATE:
                continue
            for key, name in display_names.items():
                price = parse_price(record.get(key))
                if price is not None:
                    rows.append({
                        "date": day,
                        "name": name,
                        "price": price,
                        "code": key
                    })

    result, count = normalize_fuel_rows(
        rows,
        "MICM official spreadsheet snapshot (Precios de combustibles 2010–2026)",
        "https://www.datos.gov.do/dataset/precios-de-los-combustibles"
    )
    latest_date = max(
        item["date"]
        for values in result["fuels"].values()
        for item in values
    )
    result["updated_at"] = f"{latest_date} (latest period in MICM spreadsheet)"
    print(
        f"Loaded local MICM spreadsheet snapshot: {count} observations "
        f"through {latest_date}."
    )
    return result, count


def get_micm_fuels():
    return get_micm_spreadsheet_fuels()


def get_wti_observations():
    # Prefer FRED's graph CSV endpoint. The legacy series download endpoint
    # can return a stale cached file while still responding successfully.
    today = datetime.now(timezone.utc).date()
    graph_url = (
        "https://fred.stlouisfed.org/graph/fredgraph.csv?"
        + urllib.parse.urlencode({
            "id": "DCOILWTICO",
            "cosd": START_DATE,
            "coed": today.isoformat(),
        })
    )
    legacy_url = (
        "https://fred.stlouisfed.org/series/"
        "DCOILWTICO/downloaddata/DCOILWTICO.csv"
    )
    urls = [graph_url, legacy_url]
    errors = []

    for url in urls:
        try:
            csv_text = fetch_url(
                url,
                headers={
                    "User-Agent": "DR-Oil-Prices-App/1.0",
                    "Cache-Control": "no-cache",
                    "Pragma": "no-cache",
                },
                timeout=45,
                attempts=2,
            ).decode("utf-8-sig")
            reader = csv.DictReader(io.StringIO(csv_text))
            rows = []

            for row in reader:
                day = row.get("observation_date") or row.get("DATE")
                value = row.get("DCOILWTICO")
                if day and day >= START_DATE and value not in ("", ".", None):
                    rows.append({"date": day, "price": float(value)})

            if not rows:
                errors.append(f"{url}: no observations found")
                continue

            rows.sort(key=lambda item: item["date"])
            latest_date = datetime.strptime(rows[-1]["date"], "%Y-%m-%d").date()
            age_days = (today - latest_date).days

            # FRED can lag by weekends/holidays, but a response older than a
            # week is stale and must not silently replace newer saved data.
            if age_days > 7:
                errors.append(
                    f"{url}: latest observation is {latest_date} "
                    f"({age_days} days old); rejecting stale response"
                )
                print(f"WARNING: Rejected stale WTI response: {errors[-1]}")
                continue

            print(
                f"Retrieved {len(rows)} WTI observations through "
                f"{latest_date} from {url}."
            )
            return rows

        except Exception as error:
            errors.append(f"{url}: {error}")
            print(f"WARNING: WTI source failed: {error}")

    raise RuntimeError(
        "Could not retrieve fresh WTI data. " + " | ".join(errors)
    )


def main():
    oil_output = load_existing(OIL_FILE, {
        "source": "FRED DCOILWTICO",
        "updated_at": None,
        "observations": []
    })
    fuel_output = load_existing(FUEL_FILE, {
        "source": "MICM official prices",
        "updated_at": None,
        "fuels": empty_fuels()
    })

    updated_any = False

    try:
        oil_rows = get_wti_observations()
        refreshed_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        oil_output = {
            "source": "FRED DCOILWTICO",
            "updated_at": refreshed_at,  # retained for backwards compatibility
            "data_refreshed_at": refreshed_at,
            "latest_observation_date": oil_rows[-1]["date"],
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
