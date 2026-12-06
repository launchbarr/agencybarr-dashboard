# Agencybarr Dashboard

The daily payload for dash.agencybarr.com.

`collector/collect.py` reads the public status pages (HighLevel, Stripe, OpenAI,
Google) and the HighLevel changelog, and writes `dashboard.json`.
GitHub Actions runs it every morning at 12:00 UTC (06:00 America/Chicago).

The live page fetches `dashboard.json` and renders it. No secrets are stored here.
