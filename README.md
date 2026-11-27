# DR Oil Prices App

Browser dashboard comparing official Dominican retail fuel prices (RD$/US gallon) with WTI crude (US$/barrel), from January 1, 2026 onward.

## Data sources

- **Dominican fuel prices:** MICM's official *Precios de combustibles, 2010–2026* spreadsheet, imported into `data/micm_fuel_prices_2026.csv`. Original dataset: https://www.datos.gov.do/dataset/precios-de-los-combustibles
- **Crude oil:** FRED series DCOILWTICO (WTI, USD/barrel).
- **Crude oil:** FRED series DCOILWTICO (WTI, USD/barrel).

The fuel-price updater currently reads the normalized local snapshot derived from the MICM ODS spreadsheet. It includes 45 weekly observations per fuel product from January 2 through November 6, 2026. The source workbook is weekly, so the dashboard shows weekly observations rather than fabricated daily prices. **The local snapshot does not update itself:** when MICM publishes a newer spreadsheet, replace/update `data/micm_fuel_prices_2026.csv` and run the workflow. This avoids dependence on the MICM website, which was returning an IP-block page during setup.

## Automatic updates

GitHub Actions runs daily at 11:17 UTC. It refreshes daily WTI observations from FRED, rebuilds the fuel JSON from the committed MICM spreadsheet snapshot, commits changed JSON files, and deploys the static dashboard to GitHub Pages. Fuel prices remain at the latest period in the imported spreadsheet until that source file is refreshed.

## Enable Pages

In repository **Settings → Pages**, select **GitHub Actions** as the deployment source. Then run **Actions → Update and deploy → Run workflow**.

Site URL: https://isacSamil.github.io/DR-oil-prices_app/

## API contract

The government API documents `GET /v1/fuels` with `since`, `until`, `date`, and `code` query parameters. The response contains `valid`, `meta`, and `data`; records include fuel `name`, `code`, `price`, and effective `date`. See the upstream [API source and OpenAPI specification](https://github.com/ogticrd/do-fuels-api).
