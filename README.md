# DR Oil Prices App

Browser dashboard comparing official Dominican retail fuel prices (RD$/US gallon) with WTI crude (US$/barrel), from January 1, 2026 onward.

## Data sources

- **Dominican fuel prices (primary):** Dominican Government DO Fuel Prices API, maintained by Fábrica Digital/OGTIC: https://api.digital.gob.do/v1/fuels
- **Dominican fuel prices (fallback):** MICM's official *Precios de combustibles, 2010–2026* open-data dataset. The updater discovers its CSV download URL from the Datos Abiertos portal metadata at https://www.datos.gov.do/dataset/precios-de-los-combustibles. The CSV is parsed as weekly historical observations when the API is unavailable.
- **Crude oil:** FRED series DCOILWTICO (WTI, USD/barrel).

The collector requests the government API with `since=2026-01-01`, normalizes the four main retail products, and retains their official effective dates. If the API fails or returns no usable records, it discovers and downloads the official MICM CSV dataset and parses the same four products. It filters records from `2026-01-01` onward and does not fill gaps between weekly MICM publications or invent daily prices. If both MICM sources fail, the last saved fuel data is preserved and deployment continues.

## Automatic updates

GitHub Actions runs daily at 11:17 UTC. It fetches the latest available MICM data and daily WTI observations, commits changes only when the JSON data files change, and deploys the static dashboard to GitHub Pages.

## Enable Pages

In repository **Settings → Pages**, select **GitHub Actions** as the deployment source. Then run **Actions → Update and deploy → Run workflow**.

Site URL: https://isacSamil.github.io/DR-oil-prices_app/

## API contract

The government API documents `GET /v1/fuels` with `since`, `until`, `date`, and `code` query parameters. The response contains `valid`, `meta`, and `data`; records include fuel `name`, `code`, `price`, and effective `date`. See the upstream [API source and OpenAPI specification](https://github.com/ogticrd/do-fuels-api).
