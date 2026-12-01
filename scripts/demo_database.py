"""Fill a separate DEMO database with realistic sample history.

The values are generated, not measured: every row is labeled
"Sample data (not measured)" in the server column. The real database is never
touched unless you pass it explicitly with --db.

    python scripts/demo_database.py                 # %LOCALAPPDATA%\\SpeedTracker\\demo.db
    python scripts/demo_database.py --reset         # start the demo DB from scratch
    python -m speed_tracker --db "%LOCALAPPDATA%\\SpeedTracker\\demo.db"   # open it
"""

import argparse
import random
from datetime import UTC, datetime, timedelta
from pathlib import Path

from speed_tracker.core.models import SpeedTestResult
from speed_tracker.infrastructure.paths import get_data_directory, get_database_path
from speed_tracker.infrastructure.repository import SQLiteResultRepository

SAMPLE_LABEL = "Sample data (not measured)"
TEST_HOURS = (8, 13, 19, 22)  # local-time-like slots: morning, lunch, evening peak, night


def default_demo_path() -> Path:
    return get_data_directory() / "demo.db"


def generate(days: int, now: datetime, seed: int = 42) -> list[SpeedTestResult]:
    """A plausible ~100/40 Mbps line that is slower and laggier in the evening."""
    rng = random.Random(seed)
    results = []
    local_now = now.astimezone()  # test slots are in the user's local time
    start_day = (local_now - timedelta(days=days)).replace(minute=0, second=0, microsecond=0)
    for day in range(days + 1):
        for hour in TEST_HOURS:
            moment = start_day.replace(hour=hour) + timedelta(days=day, minutes=rng.randint(0, 40))
            if moment > now:
                continue
            evening = hour in (19, 22)
            download = rng.gauss(72 if evening else 96, 9)
            upload = rng.gauss(34 if evening else 39, 3)
            ping = rng.gauss(24 if evening else 14, 3)
            if rng.random() < 0.05:  # an occasional bad moment, like real connections
                download *= 0.4
                ping *= 2.5
            results.append(
                SpeedTestResult(
                    download_mbps=round(max(download, 1.0), 2),
                    upload_mbps=round(max(upload, 1.0), 2),
                    ping_ms=round(max(ping, 1.0), 1),
                    measured_at=moment,
                    server_name=SAMPLE_LABEL,
                )
            )
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description="Create sample history for demos.")
    parser.add_argument("--db", type=Path, default=default_demo_path())
    parser.add_argument("--days", type=int, default=14, help="days of history (default 14)")
    parser.add_argument("--reset", action="store_true", help="delete the demo DB first")
    args = parser.parse_args()

    db_path: Path = args.db
    if args.reset and db_path.exists():
        if db_path.resolve() == get_database_path().resolve():
            parser.error("refusing to --reset your real Speed Tracker database")
        db_path.unlink()

    repository = SQLiteResultRepository(db_path)
    samples = generate(args.days, datetime.now(UTC))
    for sample in samples:
        repository.save(sample)
    print(f"Added {len(samples)} SAMPLE results to {db_path}")
    print(f"The demo database now holds {repository.count()} result(s).")
    print(f'Open it with:  python -m speed_tracker --db "{db_path}"')


if __name__ == "__main__":
    main()
