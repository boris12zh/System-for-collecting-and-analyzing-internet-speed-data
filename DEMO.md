# 10-minute demo — Speed Tracker

## Before the demo (once, ~5 minutes)

```console
git pull
.venv\Scripts\activate
python -m pip install -e ".[measurement,ui,dev,ui-test]"
scripts\run_checks.bat          REM should end with "All checks passed."
```

Then start the demo with **`scripts\demo.bat`**. It fills a new,
*separate* demo database (`%LOCALAPPDATA%\SpeedTracker\demo-*.db`, path printed in
the terminal) with 14 days of sample history and opens the sign-in dialog. Sign in as
**`demo`** with password **`demo-only-2026`**. Sample rows
are labeled **"Sample data (not measured)"** in the Server column — say so.

Have open and ready: VS Code with the project, the GitHub repository page,
Excel (for the CSV), and the terminal.

## Timeline

| Time | What to show | What to say |
|---|---|---|
| 0:00–1:00 | GitHub repo page | The problem (US01): people can't prove their internet is slower than paid for. Speed Tracker measures download, upload and ping, keeps a history, computes statistics and exports them. |
| 1:00–2:30 | VS Code: `src/speed_tracker/` tree | Architecture (US02): `core` = pure logic, `infrastructure` = SQLite / speedtest.net / files, `ui` = PySide6 with MVP. The UI never talks to the database directly; the presenter does. Tests run without internet. |
| 2:30–5:00 | The window | History table and statistics come from the database. Click **Start speed test**: the button disables, ping appears first, then download, then upload — live, while the window stays responsive (the test runs on a background thread). A new row appears at the top and the statistics update. |
| 5:00–6:30 | Period selector, export buttons | Choose **Last 7 days** → table and statistics change. **Export CSV…** → open in Excel. **Export JSON…** → open in VS Code and point at the `summary` block (min/max/mean/median/std dev). |
| 6:30–7:30 | Error handling | Turn Wi-Fi off, click Start → red banner: "No internet connection: speedtest.net could not be reached…", nothing saved. Turn Wi-Fi on. Start a test and try to close the window → refused with a message until the test ends. |
| 7:30–8:30 | Terminal | The backend works without the UI: `python -m speed_tracker --db DEMO_DB --username demo stats --days 7`, then the same with `export json out.json` (`DEMO_DB` = the path printed by `demo.bat`). |
| 8:30–9:30 | Terminal: `scripts\run_checks.bat`; GitHub **Actions** tab | Quality: ruff, strict mypy, 138 automated tests (unit, integration, pytest-qt UI tests) with ~95% coverage, plus smoke tests of the installer. Tests use fakes, never the real network. The same checks run on GitHub for every push. |
| 9:30–10:00 | `dist\installer\SpeedTrackerSetup.exe`, Start menu | The finished product: a normal Windows installer (no admin rights, English/Bulgarian); uninstalling keeps the history. Progress per sprint in GitHub commits and CHANGELOG. Questions. |

## If something goes wrong

| Problem | What to do |
|---|---|
| School network blocks speedtest.net | Show the error banner as the error-handling demo; the sample history still shows history, statistics and export. Use a phone hotspot for the live test if available. |
| A live test takes long (30–60 s) | Keep talking about the architecture while it runs — that is the "window stays responsive" point. |
| The window doesn't open | `pip install -e ".[ui]"` was skipped; meanwhile demo the CLI (`list`, `stats`, `export`). |
| Need a clean start | Run `scripts\demo.bat` again — it creates a new demo database. |
