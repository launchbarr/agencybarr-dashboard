# Agencybarr Dashboard

The daily payload for dash.agencybarr.com.

`collector/collect.py` reads the public status pages (HighLevel, Stripe, OpenAI,
Google) and the HighLevel changelog, and writes `dashboard.json`.
GitHub Actions runs it hourly at :07 (`7 * * * *`) and commits only when the content changed.

The live page fetches `dashboard.json` and renders it. No secrets are stored here.
