"""Validate, import and publish official product catalog snapshots."""
from argparse import ArgumentParser
import json
from pathlib import Path
from typing import get_args

from app.schemas.cloud_product_catalog import CatalogDataset, Provider

SNAPSHOTS = Path(__file__).resolve().parents[1] / "app" / "catalog_data"


def read_datasets(path: Path, provider: str | None) -> list[CatalogDataset]:
    names = [provider] if provider else get_args(Provider)
    result = []
    for name in names:
        dataset = CatalogDataset.model_validate_json((path / f"{name}.json").read_bytes())
        if dataset.provider != name:
            raise ValueError(f"{name}.json contains a different provider")
        result.append(dataset)
    return result


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=SNAPSHOTS)
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("validate", "import"):
        sub = commands.add_parser(command)
        sub.add_argument("--provider", choices=get_args(Provider))
        if command == "import":
            sub.add_argument("--stage-only", action="store_true", help="import without moving the active version")
    activate = commands.add_parser("activate")
    activate.add_argument("provider", choices=get_args(Provider))
    activate.add_argument("version")
    args = parser.parse_args()

    if args.command == "validate":
        for dataset in read_datasets(args.directory, args.provider):
            print(f"{dataset.provider}/{dataset.version}: {len(dataset.products)} products")
        return

    from app.database.session import SessionLocal
    from app.services.cloud_product_catalog import activate_version, import_dataset
    if args.command == "activate":
        with SessionLocal.begin() as db:
            activate_version(db, args.provider, args.version)
        print(f"Published {args.provider}/{args.version}")
        return

    datasets = read_datasets(args.directory, args.provider)
    with SessionLocal.begin() as db:
        results = [import_dataset(db, data, publish=not args.stage_only) for data in datasets]
    for result in results:
        print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
