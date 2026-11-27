# DR Oil Prices App

Browser dashboard comparing official Dominican retail fuel prices (RD$/US gallon) with WTI crude (US$/barrel), from January 1, 2026 onward.

## Data sources

- **Dominican fuel prices:** Dominican Government DO Fuel Prices API, an open API maintained by Fábrica Digital/OGTIC that exposes MICM fuel-price publications. Endpoint: https://api.digital.gob.do/v1/fuels
- **Crude oil:** FRED series DCOILWTICO (WTI, USD/barrel).

The collector requests the government API with `since=2026-01-01`, normalizes the four main retail products, and retains their official effective dates. It does not fill gaps between weekly MICM publications or invent daily prices.

## Automatic updates

GitHub Actions runs daily at 11:17 UTC. It fetches the latest available MICM data and daily WTI observations, commits changes only when the JSON data files change, and deploys the static dashboard to GitHub Pages.

## Enable Pages

In repository **Settings → Pages**, select **GitHub Actions** as the deployment source. Then run **Actions → Update and deploy → Run workflow**.

Site URL: https://isacSamil.github.io/DR-oil-prices_app/

## API contract

The government API documents `GET /v1/fuels` with `since`, `until`, `date`, and `code` query parameters. The response contains `valid`, `meta`, and `data`; records include fuel `name`, `code`, `price`, and effective `date`. See the upstream [API source and OpenAPI specification](https://github.com/ogticrd/do-fuels-api).
