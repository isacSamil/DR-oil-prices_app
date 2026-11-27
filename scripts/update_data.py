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
    # Discover the official CSV resource from the MICM dataset metadata rather
    # than hard-coding a temporary file-download URL.
    metadata = json.loads(fetch_url(
        MICM_DATASET_API,
        headers={"Accept": "application/json", "User-Agent": "DR-Oil-Prices-App/1.0"},
        timeout=45,
        attempts=2
    ).decode("utf-8"))
    if not metadata.get("success"):
        raise RuntimeError("Open Data portal did not return dataset metadata.")

    resources = metadata.get("result", {}).get("resources", [])
    csv_resources = [
        item for item in resources
        if str(item.get("format", "")).strip().lower() == "csv"
        and item.get("url")
    ]
    if not csv_resources:
        raise RuntimeError("No CSV resource was listed for the MICM fuel dataset.")

    errors = []
    for resource in csv_resources:
        url = resource["url"]
        try:
            raw = fetch_url(url, timeout=60, attempts=2)
            text = raw.decode("utf-8-sig")
            sample = text[:4096]
            try:
                dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
            except csv.Error:
                dialect = csv.excel
            reader = csv.DictReader(io.StringIO(text), dialect=dialect)
            if not reader.fieldnames:
                raise RuntimeError("CSV file has no header row.")

            headers = {normalize(header): header for header in reader.fieldnames}
            date_header = next(
                (headers[key] for key in (
                    "periodo semanal", "periodo", "fecha", "date"
                ) if key in headers),
                None
            )
            if not date_header:
                raise RuntimeError(
                    "Could not identify the weekly period/date column in MICM CSV. "
                    f"Headers: {reader.fieldnames}"
                )

            rows = []
            for record in reader:
                day = parse_date(record.get(date_header))
                if not day or day < START_DATE:
                    continue
                for fuel_key, aliases in FUEL_COLUMNS.items():
                    price_header = next(
                        (headers[alias] for alias in aliases if alias in headers),
                        None
                    )
                    if not price_header:
                        continue
                    price = parse_price(record.get(price_header))
                    if price is None:
                        continue
                    display_names = {
                        "premium": "Gasolina Premium",
                        "regular": "Gasolina Regular",
                        "diesel": "Gasoil Óptimo",
                        "diesel_regular": "Gasoil Regular",
                    }
                    rows.append({
                        "date": day,
                        "name": display_names[fuel_key],
                        "price": price,
                        "code": fuel_key
                    })

            result, count = normalize_fuel_rows(
                rows,
                "MICM official open-data CSV (2010–2026)",
                url
            )
            print(f"Loaded MICM spreadsheet fallback: {count} observations from {url}")
            return result, count
        except Exception as error:
            errors.append(f"{url}: {error}")
            print(f"WARNING: MICM CSV resource failed: {error}")

    raise RuntimeError("Could not read MICM spreadsheet CSV. " + " | ".join(errors))


def get_micm_fuels():
    # Prefer the official downloadable dataset: one request returns the full
    # historical series, unlike the API's single-week default response.
    try:
        return get_micm_spreadsheet_fuels()
    except Exception as csv_error:
        print(f"WARNING: Official MICM CSV failed; trying government API: {csv_error}")
        try:
            return get_micm_api_fuels()
        except Exception as api_error:
            raise RuntimeError(
                f"Official CSV failed: {csv_error}. MICM API fallback failed: {api_error}"
            ) from api_error

def get_wti_observations():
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
