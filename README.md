# C16 Job Finder
A small Toronto-area job and recruitment tracker. Open index.html directly for the research snapshot, or publish from main / (root) with GitHub Pages.

The initial board has seven historical leads and three agencies. Click a row to see source information and record a stage, contact, follow-up or notes. Use Backup to transfer your data. Changes live in localStorage on the current origin and browser. Keep JSON backups private and out of Git. Anyone with access to the browser profile or scripts running on the same origin could see those changes.

## Vacancy discovery
The scheduled workflow runs collect.py every six hours and can also be started in Actions. It queries public Lever and Greenhouse feeds for Air-tek, Tali AI, Numeris, ChargeLab and CapIntel. No credentials beyond GitHub's built-in workflow token are needed. The workflow needs contents write permission. Run locally with Python 3 and serve with python3 -m http.server for local testing. The Pages site fetches feed.json from the main branch so updates do not depend on a new Pages build.

New results are unreviewed. A board can be incomplete. Disappearance from a feed does not prove a role closed. Check the original application page before applying. Screening means the form asks about work authorization. International means overseas candidates are considered. Neither confirms employer participation in C16. Fit labels for the initial leads are editorial estimates for enterprise software support. Agency discovery and adding leads from other platforms are manual in this version.
