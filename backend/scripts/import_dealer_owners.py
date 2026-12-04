import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.domains._adapters import _session_factory
from app.domains.machine_ownership import service
from app.domains.machine_ownership.models import Base
import app.domains.point_table.models

ap = argparse.ArgumentParser()
ap.add_argument("file")
ap.add_argument("--replace", action="store_true", help="wipe ownership + history + conflicts and reload (be sure)")
a = ap.parse_args()

factory = _session_factory()
Base.metadata.create_all(factory.kw["bind"])
with factory() as db:
    try:
        print(json.dumps(service.import_dealer_file(db, a.file, "import-script", a.replace), indent=2))
    except service.OwnershipError as e:
        raise SystemExit(f"error: {e}")