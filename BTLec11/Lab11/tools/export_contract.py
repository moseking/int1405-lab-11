"""Export or check the checked-in OpenAPI 3.0 YAML."""

import argparse
from pathlib import Path

from openapi_spec_validator import validate
import yaml

from app.main import app

TARGET = Path(__file__).resolve().parents[2] / "openapi.yaml"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    document = app.openapi()
    validate(document)
    if args.check:
        if yaml.safe_load(TARGET.read_text(encoding="utf-8")) != document:
            raise SystemExit("openapi.yaml differs from the service contract")
        print(f"OpenAPI {document['openapi']} valid and in sync; {len(document['paths'])} paths")
    else:
        TARGET.write_text(yaml.safe_dump(document, sort_keys=False), encoding="utf-8")
        print(f"Exported {TARGET.name} ({document['openapi']})")


if __name__ == "__main__":
    main()

