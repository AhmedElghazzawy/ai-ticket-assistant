# Uptime monitor (about 3 minutes, free)

Render's free plan puts the app to sleep after about 15 minutes without a visitor, and the next visitor
waits (24 s on 2026-12-22). A monitor that opens `/api/health` every 5 minutes keeps it awake.
The endpoint does not touch the database or call Gemini, so it uses no quota. GitHub's scheduled job
stays as a backup: it runs only every 4–7 hours.

The maintainer sets it up, because it needs an account:
1. Create a free account at https://uptimerobot.com (no card; the free plan checks every 5 minutes).
2. Choose **New monitor** and the type **HTTP / website**.
3. URL: `https://bseu-helpdesk.onrender.com/api/health`; name: `BŞEÜ helpdesk`; interval: 5 minutes.
4. Keep the e-mail alert on and create the monitor.

**Check:** after an hour the monitor shows only "Up", and the site opens at once after a long break.

**Limit to know:** Render gives 750 free hours a month per workspace. One service awake all month uses
up to 744, so a second free service in the same workspace would run out of hours.
