# DR Oil Prices App

Browser dashboard comparing Dominican fuel prices (RD$/gallon) with WTI crude (US$/barrel), from January 1, 2026 onward.

GitHub Actions fetches daily WTI observations from the public FRED DCOILWTICO CSV and deploys the site to GitHub Pages.

The MICM official fuel-price feed has not yet been verified or connected. The fuel data file is intentionally empty until an authoritative source is configured; no prices are fabricated.

Enable Pages in repository Settings → Pages by selecting GitHub Actions, then run Actions → Update and deploy → Run workflow. Site URL: https://isacSamil.github.io/DR-oil-prices_app/