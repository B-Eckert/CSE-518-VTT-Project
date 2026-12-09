"""Make a consistent, full operator backup using SQLite's online backup API."""
import argparse
import sqlite3
from contextlib import closing
from pathlib import Path
import os

root=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument("destination",type=Path)
parser.add_argument("--database",type=Path,default=Path(os.environ.get("BTT_DB",root/"runtime/campaigns.sqlite3")))
args=parser.parse_args()
if not args.database.is_file():parser.error("Database does not exist")
try:
    with args.destination.open("xb"):pass
except FileExistsError:parser.error("Choose a new destination")
try:
    with closing(sqlite3.connect(args.database.resolve().as_uri()+"?mode=ro",uri=True)) as source, closing(sqlite3.connect(args.destination)) as target:
        source.backup(target)
        if target.execute("PRAGMA integrity_check").fetchone()!=("ok",):raise RuntimeError("Backup integrity check failed")
except BaseException:
    args.destination.unlink(missing_ok=True)
    raise
print("Backup verified:",args.destination)
