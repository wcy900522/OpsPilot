"""Activate the validated Phase 2 catalog on the existing backend service."""
from datetime import datetime, timezone
import fcntl
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

from sqlalchemy import func, inspect, select, text

from app.core.config import settings
from app.database.session import engine, SessionLocal
from app.models.cloud_product_catalog import CloudCatalogResourceType
from app.services.cloud_product_catalog import list_products, product_detail
from scripts.cloud_product_catalog import SNAPSHOTS, read_datasets

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
BACKEND = ROOT / "backend"
RELEASE = HERE.name
BACKUP = ROOT.parent / "backups" / RELEASE
UI_RECEIPT = HERE.parent / "latest-ui-release.json"
REVISION_BEFORE = "0010_ssl_certificates"
REVISION_AFTER = "0011_cloud_product_catalog"
SERVICE = "infracontrolhub-api"
SCHEDULER = "infracontrolhub-scheduler"
SCRIPT_PATH = "/api/cloud-resource-center/product-catalog"
CATALOG_ROUTES = (
    SCRIPT_PATH, SCRIPT_PATH + "/versions", SCRIPT_PATH + "/aliyun/ecs",
    SCRIPT_PATH + "/aliyun/ecs/discovery?account_id=1",
)
LEGACY_ROUTES = (
    "/api/auth/me", "/api/resources/filters", "/api/resources/type-catalog",
    "/api/cloud-resource-center/overview",
)
TABLES = {
    "cloud_catalog_releases", "cloud_catalog_publications", "cloud_catalog_products",
    "cloud_catalog_resource_types",
}
SOURCE_ADDITIONS = {
    "app/api/router.py": (
        b"    cloud_product_catalog,\n",
        b"api_router.include_router(cloud_product_catalog.router)\n",
    ),
    "app/models/__init__.py": (
        b"\nfrom app.models.cloud_product_catalog import (\n"
        b"    CloudCatalogProduct, CloudCatalogPublication, CloudCatalogRelease, CloudCatalogResourceType,\n"
        b")\n",
    ),
}
SOURCES = (
    *SOURCE_ADDITIONS, "app/api/cloud_product_catalog.py", "app/models/cloud_product_catalog.py",
    "app/schemas/cloud_product_catalog.py", "app/services/cloud_product_catalog.py",
    "alembic/versions/0011_cloud_product_catalog.py", "scripts/cloud_product_catalog.py",
    *(str(path.relative_to(BACKEND)) for path in sorted(SNAPSHOTS.glob("*.json"))),
)
HTTP = build_opener(ProxyHandler({}))


def now():
    return datetime.now(timezone.utc).isoformat()


def digest_file(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def record(path, obj):
    pending = path.with_suffix(".pending")
    pending.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n")
    pending.replace(path)


def request(path, *, proxy=False):
    host = "http://127.0.0.1" if proxy else "http://127.0.0.1:8000"
    headers = {"Cache-Control": "no-cache"}
    if proxy:
        headers["Host"] = "129.211.221.190"
    try:
        with HTTP.open(Request(host + path, headers=headers), timeout=5) as res:
            return res.status, res.read()
    except HTTPError as error:
        return error.code, b""


def unit_active(unit):
    subprocess.run(["systemctl", "is-active", "--quiet", unit], check=True, timeout=12)


def wait_ready():
    for _ in range(30):
        try:
            status, body = request("/api/health/ready")
            if status == 200 and json.loads(body)["data"]["status"] == "healthy":
                return
        except (OSError, ValueError, KeyError):
            pass
        time.sleep(1)
    raise RuntimeError("API readiness did not recover")


def restart_api():
    subprocess.run(["systemctl", "restart", SERVICE], check=True, timeout=50)
    wait_ready()


def database_state():
    with engine.connect() as conn:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        revision = conn.scalar(text("SELECT version_num FROM alembic_version"))
        tables = inspect(conn).get_table_names()
        active_syncs = conn.scalar(text("SELECT count(*) FROM sync_tasks WHERE status IN ('queued', 'running')"))
        counts = {name: conn.scalar(text(f'SELECT count(*) FROM "{name}"'))
                  for name in ("cloud_accounts", "cloud_resources", "cloud_resource_type_catalog", "sync_tasks")}
    return {"revision": revision, "catalog_tables": sorted(TABLES.intersection(tables)),
            "active_syncs": active_syncs, "counts": counts}


def verified_dump():
    destination = BACKUP / "database-before.dump"
    assert settings.postgres_host in {"localhost", "127.0.0.1"} and settings.postgres_port == 5432
    fd = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as stream:
        subprocess.run([
            "docker", "exec", "cloudcmdb-pg", "pg_dump", "--format=custom", "--no-owner", "--no-privileges",
            "--username", settings.postgres_user, "--dbname", settings.postgres_db,
        ], stdout=stream, stderr=subprocess.PIPE, check=True, timeout=90)
        stream.flush()
        os.fsync(stream.fileno())
    with destination.open("rb") as stream:
        contents = subprocess.run(["docker", "exec", "-i", "cloudcmdb-pg", "pg_restore", "--list"],
                                  stdin=stream, capture_output=True, check=True, timeout=30).stdout
    assert destination.stat().st_size > 1000 and all(
        entry in contents for entry in (b"TOC Entries", b"cloud_resources", b"cloud_resource_type_catalog", b"alembic_version")
    )
    return {"path": str(destination), "bytes": destination.stat().st_size,
            "sha256": digest_file(destination), "archive_verified": True}


def archive_sources():
    manifest = {}
    for name in SOURCES:
        source = BACKEND / name
        saved = BACKUP / "source-after" / name
        saved.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, saved)
        manifest[name] = digest_file(saved)
    for name, additions in SOURCE_ADDITIONS.items():
        original = (BACKUP / "source-after" / name).read_bytes()
        for line in additions:
            assert original.count(line) == 1, name
            original = original.replace(line, b"", 1)
        destination = BACKUP / "source-before" / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(original)
        compile(original, name, "exec")
    return manifest


def restore_routes(manifest):
    for name in SOURCE_ADDITIONS:
        assert digest_file(BACKEND / name) == manifest[name], f"Source changed since release: {name}"
    for name in SOURCE_ADDITIONS:
        target = BACKEND / name
        pending = target.with_suffix(".py.catalog-rollback")
        pending.write_bytes((BACKUP / "source-before" / name).read_bytes())
        shutil.copystat(target, pending)
        pending.replace(target)


def ui_unchanged(expected):
    status, body = request("/", proxy=True)
    assert status == 200 and sha256(body).hexdigest() == expected
    assert digest_file(ROOT / "frontend/dist/index.html") == expected


def verify_catalog(datasets, expected_ui):
    units = {}
    for unit in (SERVICE, SCHEDULER):
        unit_active(unit)
        units[unit] = True
    wait_ready()
    state = database_state()
    assert state["revision"] == REVISION_AFTER and set(state["catalog_tables"]) == TABLES
    status, body = request("/api/health/ready", proxy=True)
    assert status == 200 and json.loads(body)["data"]["status"] == "healthy"
    public_guards = {}
    for path in (*CATALOG_ROUTES, *LEGACY_ROUTES):
        status, _ = request(path, proxy=True)
        assert status == 401, f"{path}: expected 401, got {status}"
        public_guards[path] = status
    ui_unchanged(expected_ui)

    expected = {dataset.provider: len(dataset.products) for dataset in datasets}
    expected_types = sum(len(entry.resource_types) for dataset in datasets for entry in dataset.products)
    with SessionLocal() as db:
        db.execute(text("SET TRANSACTION READ ONLY"))
        metadata = list_products(db, page_size=1)
        assert metadata["total"] == sum(expected.values())
        assert len(metadata["categories"]) == 16
        assert all(row["official_total"] is None for row in metadata["versions"])
        assert metadata["summary"]["resource_types"] == expected_types
        assert db.scalar(select(func.count(CloudCatalogResourceType.id))) == expected_types
        observed = {provider: list_products(db, provider=provider, page_size=1)["total"] for provider in expected}
        assert observed == expected
        detail = product_detail(db, "aliyun", "ecs")
        assert detail["name"] == "云服务器 ECS" and len(detail["resource_types"]) == 8
        assert metadata["items"][0]["resource_count"] is None
        assert list_products(db, provider="ucloud", keyword="UHost", page_size=1)["total"] >= 1
    return {"database": state, "product_counts": observed, "resource_type_mappings": expected_types,
            "public_guards": public_guards, "api_ready": True, "services": units, "frontend_index_verified": True}


def test_candidate():
    command = [
        "bash", "/work/my_cmdb/ops-diagnostics/run-guarded.sh", "env", "-u", "TEST_DATABASE_URL", "-u", "TEST_REDIS_URL",
        "PYTHONDONTWRITEBYTECODE=1", str(BACKEND / ".venv/bin/python"), "-m", "pytest", "-q", "-p", "no:cacheprovider",
        "tests/test_cloud_product_catalog.py", "tests/test_extended_cloud_inventory.py",
        "tests/test_cloud_providers.py", "tests/test_cloud_sync_scope.py", "tests/test_cmdb_sync_safety.py",
    ]
    with (HERE / "regression.log").open("w") as stream:
        subprocess.run(command, cwd=BACKEND, check=True, stdout=stream, stderr=subprocess.STDOUT, timeout=120)
    assert "112 passed" in (HERE / "regression.log").read_text()


def publish():
    assert not (HERE / "release.json").exists()
    assert not BACKUP.exists()
    test_candidate()
    unit_active(SERVICE)
    unit_active(SCHEDULER)
    wait_ready()
    ui = json.loads(UI_RECEIPT.read_text())
    expected_ui = ui["released_index_sha256"]
    ui_unchanged(expected_ui)
    assert request(SCRIPT_PATH)[0] == 404
    assert all(request(route)[0] == 401 for route in LEGACY_ROUTES)
    datasets = read_datasets(SNAPSHOTS, None)
    assert sum(len(dataset.products) for dataset in datasets) == 1493
    state_before = database_state()
    assert state_before["revision"] == REVISION_BEFORE
    assert not state_before["catalog_tables"] and not state_before["active_syncs"]
    BACKUP.mkdir(mode=0o700, parents=True)
    source_manifest = archive_sources()
    dump = verified_dump()
    record(HERE / "database-backup.json", dump)
    assert all(digest_file(BACKEND / name) == sha for name, sha in source_manifest.items())
    report = {"release_id": RELEASE, "frontend_release": ui["release_id"], "deployment_complete": False,
              "started_at": now(), "database_before": state_before, "database_backup": dump,
              "backup_directory": str(BACKUP), "source_sha256": source_manifest, "candidate_tests": 112}
    record(HERE / "release.json", report)
    attempted_restart = False
    try:
        with (HERE / "migration.log").open("w") as log:
            subprocess.run([sys.executable, "-m", "alembic", "upgrade", REVISION_AFTER],
                           cwd=BACKEND, stdout=log, stderr=subprocess.STDOUT, check=True, timeout=90)
        with (HERE / "catalog-import.log").open("w") as log:
            subprocess.run([sys.executable, "-m", "scripts.cloud_product_catalog", "import"],
                           cwd=BACKEND, stdout=log, stderr=subprocess.STDOUT, check=True, timeout=120)
        for _ in range(20):
            if database_state()["active_syncs"] == 0:
                break
            time.sleep(2)
        else:
            raise RuntimeError("Active cloud sync tasks require a later API restart")
        attempted_restart = True
        restart_api()
        report["verification"] = verify_catalog(datasets, expected_ui)
        report["deployment_complete"] = True
        report["published_at"] = now()
        record(HERE / "release.json", report)
    except Exception as exc:
        report["failure"] = str(exc)
        try:
            restore_routes(source_manifest)
            if attempted_restart:
                restart_api()
            assert request(SCRIPT_PATH)[0] == 404
            ui_unchanged(expected_ui)
            report["api_routes_restored"] = True
            report["database_after_rollback"] = database_state()
        finally:
            record(HERE / "release.json", report)
        raise
    print(json.dumps({
        "release_id": RELEASE, "migration": REVISION_AFTER, "products": report["verification"]["product_counts"],
        "resource_type_mappings": report["verification"]["resource_type_mappings"], "api_ready": True,
    }, ensure_ascii=False))


def rollback():
    report = json.loads((HERE / "release.json").read_text())
    assert report["deployment_complete"] and request(SCRIPT_PATH)[0] == 401
    assert database_state()["active_syncs"] == 0, "Wait for cloud synchronization to finish before restarting"
    restore_routes(report["source_sha256"])
    restart_api()
    assert request(SCRIPT_PATH)[0] == 404 and all(request(path)[0] == 401 for path in LEGACY_ROUTES)
    report.update(deployment_complete=False, api_routes_restored=True, rolled_back_at=now(),
                  database_after_rollback=database_state())
    record(HERE / "release.json", report)
    print("Catalog API rolled back. The additive schema and imported catalog versions were retained.")


if __name__ == "__main__":
    with (HERE / "release.lock").open("a") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        {"publish": publish, "rollback": rollback}[sys.argv[1]]()
