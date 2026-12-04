import json
from pathlib import Path

_DIRECTORY_PATH = Path(__file__).parent / "domain_directory.json"


def look_up_domain(domain: str) -> dict | None:
    with open(_DIRECTORY_PATH) as f:
        directory = json.load(f)
    return directory.get(domain.strip().lower())


def list_companies() -> list[str]:
    with open(_DIRECTORY_PATH) as f:
        directory = json.load(f)
    companies = {entry["company"] for entry in directory.values() if entry.get("company")}
    return sorted(companies)