# Player Over/Under

NHL and NBA player props, built, graded and shown without Claude.

- **Every day, about 4 PM Eastern:** grades last night, pulls FanDuel lines, builds tonight's list.
- **Every 30 minutes after that, until about 10:30 PM:** checks injuries and sends an alert if someone on the list is ruled out.
- **Fridays:** recalibrates from the graded results.

## Setup
1. Settings > Secrets and variables > Actions > New repository secret: `SGO_KEY` (your SportsGameOdds key). For phone alerts, also add `NTFY_TOPIC` (any long, hard-to-guess name) and follow the same name in the ntfy app.
2. Settings > Pages > Source: **GitHub Actions**.
3. Actions > Player Over/Under > Run workflow.

The app is at `https://<your GitHub name>.github.io/<repository name>/`. Never put a key in a file here: this repository is public.
