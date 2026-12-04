# Scott’s Trading Post inventory

The storefront fetches the public JSON feed at
`https://trev.cmforgedbyfire.com/api/scotts-trading-post/inventory`.
Only item numbers, titles, prices, currencies, conditions, categories and eBay-hosted
image URLs are returned. There is no public seller authorization or administration
endpoint. The old checked-in CSV snapshot is no longer used by the storefront.

Run from the website checkout:

```powershell
py -3 tools/trading-post/ebay_service.py --run --force
py -3 tools/trading-post/ebay_service.py --authorize
py -3 -m unittest discover -s tools/trading-post -p "test_ebay*.py"
```

Live sync requires an enabled Production keyset and renewable seller consent for
`scottstradingpost`. The job reads a private UTF-8 JSON file at
`%LOCALAPPDATA%\Scotts Trading Post\secrets\ebay.json` with the fields
`client_id`, `client_secret`, `redirect_uri` (eBay RuName), and `refresh_token`.
The one-time OAuth link uses expiring, single-use state; its callback validates
the seller and saves the grant here automatically. Keep this file outside Git,
public routes, and logs. The callback must be registered in eBay as
`https://trev.cmforgedbyfire.com/api/scotts-trading-post/oauth/callback`.

The job verifies the seller, retrieves all pages and atomically replaces the private
public-feed cache after validation. Failures preserve the last good catalog. The
page shows the update time and warns after 30 minutes without a successful refresh.
If the gateway is unavailable, visitors can still use the direct eBay seller link.
New inventory does not require a GitHub commit or Pages deployment.

The sync retrieves full eBay category paths with `GetItem`, caching them privately
in `listing-categories.json` for up to 24 hours (renamed/new items refresh immediately).
Removed listings are pruned on each successful sync; account deletion also removes
this cache. Missing categories fail the refresh rather than publish an incomplete
classification. Website filters keep trading cards separate and group everything
else under **Storage Finds**, with subcategories such as Electronics and Collectibles.

`install-task.ps1` installs `Scotts Trading Post eBay Sync`, running every five
minutes and at the owner's Windows logon, without a visible window. It processes
signed deletion notices on each run and refreshes listings approximately every
15 minutes. Windows must be awake with the owner logged on; public availability
also requires the existing TreV gateway and Cloudflare service. No new firewall
port, App Master change, or public owner API is needed.

Inspect `%LOCALAPPDATA%\Scotts Trading Post\worker-status.json` and Task Scheduler
for status. No tokens are recorded there. See `NOTIFICATIONS.md` for verified
notice processing and the connected-seller stop/purge behavior. A deletion stop
flag requires owner review; merely authorizing again does not override it.
