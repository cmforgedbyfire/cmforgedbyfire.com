# eBay account deletion notification intake

Public endpoint: `https://trev.cmforgedbyfire.com/api/scotts-trading-post/ebay/account-deletion`

The existing TreV HTTPS gateway forwards only this exact route to
`ebay_notifications.py`. Its existing Cloudflare hostname and certificate remain
in use. App Master and other app routes are not modified.

Private settings are in `%LOCALAPPDATA%\Scotts Trading Post\secrets\notifications.json`.
The verification token never belongs in the website repository. Notifications go
to `%LOCALAPPDATA%\Scotts Trading Post\notifications.sqlite3` and are acknowledged
only after durable commit. Invalid bodies are rejected, exact retries deduplicate,
and a full/unavailable queue returns an error for eBay to retry.

`ebay_service.py --run` verifies queued signatures using public keys retrieved
from eBay with application credentials. Unverified messages never trigger deletion.
Invalid signatures are discarded; network failures retain notices for retry.
Verified notices for other accounts are discarded because no such account data is
held. A matching connected-seller notice writes a stop flag, removes the service's
public inventory cache, preview, seller identifiers and grant, and makes the public
feed return an unavailable state. App credentials remain to validate later notices.
SQLite secure deletion is enabled when processing raw notices.

The five-minute scheduled task handles notices even before seller consent; actual
listing refreshes require the refresh token and run about every fifteen minutes.
Application credentials, token caches, OAuth state and feed storage all live under
the private user directory, with no secrets in this repository. New integrations
holding additional sellers' or buyers' data must extend subject matching and purge
handling before collecting that data.

Run tests: `python -m unittest discover -s tools/trading-post -p "test_ebay*.py"`.
