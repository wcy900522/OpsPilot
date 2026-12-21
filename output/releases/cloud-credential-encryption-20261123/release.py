"""Activate or roll back bound cloud credentials on the native production services."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import grp
import hashlib
import hmac
import json
import logging
import os
from pathlib import Path
import signal
import subprocess
import time
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

from sqlalchemy import select, text

from app.core.cloud_credentials import FIELDS, LEGACY_PREFIX, load_cloud_credential_key, read_cloud_credential
from app.core.config import settings
from app.database.session import SessionLocal
from app.models.cloud_account import CloudAccount
from app.services.providers import provider_from_account
from scripts.cloud_credential_encryption import process_credentials

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[2]
BACKUP = PROJECT.parent / "backups" / HERE.name
SNAPSHOT = BACKUP / "cloud-accounts-before.json"
RECEIPT = HERE / "release.json"
KEY = Path("/etc/opspilot/cloud-account.key")
RECOVERY = Path("/var/lib/opspilot/key-recovery/cloud-account.key")
CONFIG = KEY.with_name("cloud-account-encryption.env")
SERVICES = ("infracontrolhub-api", "infracontrolhub-scheduler")
DROP_INS = tuple(
    Path(f"/etc/systemd/system/{service}.service.d/52-cloud-account-encryption.conf")
    for service in SERVICES
)
HTTP = build_opener(ProxyHandler({}))
ACTIVE = {
    "sync_tasks": "status = 'running'",
    "cloud_resource_task": "status = 'running'",
    "finops_tasks": "status = 'running'",
    "automation_execution": "status = 'running'",
    "ops_sessions": "status = 'online' AND ended_at IS NULL",
    "ops_sessions_unified": "status = 'online' AND ended_at IS NULL",
    "kubernetes_exec_sessions": "status IN ('connecting','running','active') AND ended_at IS NULL",
}
PROBE_REGIONS = {"baidu": ["bj"], "huawei": ["cn-north-4"], "jdcloud": ["cn-north-1"]}


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def write_new(path: Path, contents: bytes, mode: int, group: int = 0) -> None:
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, mode)
    with os.fdopen(descriptor, "wb") as stream:
        os.fchown(stream.fileno(), 0, group)
        os.fchmod(stream.fileno(), mode)
        stream.write(contents)
        stream.flush()
        os.fsync(stream.fileno())


def replace(path: Path, contents: bytes, mode: int) -> None:
    staged = path.with_name(path.name + ".next")
    write_new(staged, contents, mode)
    staged.replace(path)


def record(value: dict) -> None:
    replace(RECEIPT, (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode(), 0o644)


def systemctl(*args: str) -> str:
    result = subprocess.run(["systemctl", *args], check=True, capture_output=True, text=True, timeout=85)
    return result.stdout.strip()


def probe(path: str) -> tuple[int, bytes]:
    request = Request("http://127.0.0.1" + path, headers={"Host": "129.211.221.190"})
    try:
        with HTTP.open(request, timeout=3) as response:
            return response.status, response.read()
    except HTTPError as error:
        return error.code, b""


def health() -> bool:
    status, body = probe("/api/health/ready")
    return status == 200 and json.loads(body).get("data", {}).get("status") == "healthy"


def pid(service: str) -> int:
    return int(systemctl("show", service, "--property=MainPID", "--value"))


def service_state(writes: bool | None = None) -> dict:
    require(health(), "API readiness failed")
    require(probe("/api/accounts")[0] == 401, "Anonymous account access was not rejected")
    pids = {service: pid(service) for service in SERVICES}
    require(all(pids.values()), "A production service is not running")
    heartbeat_path = Path(f"/proc/{pids[SERVICES[1]]}/root/tmp/opspilot-scheduler-heartbeat")
    require(0 <= time.time() - float(heartbeat_path.read_text()) < 45, "Scheduler heartbeat is stale")
    if writes is not None:
        expected = {f"CLOUD_ACCOUNT_KEY_FILE={KEY}".encode(), f"CLOUD_ACCOUNT_BOUND_WRITES={str(writes).lower()}".encode()}
        for active_pid in pids.values():
            environment = Path(f"/proc/{active_pid}/environ").read_bytes().split(b"\0")
            require(expected.issubset(environment), "A production service has the wrong encryption configuration")
    return {"api_ready": True, "anonymous_accounts": 401, "scheduler_heartbeat": True, "pids": pids}


def active_work() -> dict:
    with SessionLocal() as db:
        db.execute(text("SET TRANSACTION READ ONLY"))
        return {
            table: db.scalar(text(f"SELECT count(*) FROM {table} WHERE {predicate}"))
            for table, predicate in ACTIVE.items()
        }


def wait_idle(max_seconds: int = 55) -> None:
    deadline = time.monotonic() + max_seconds
    while time.monotonic() < deadline:
        state = active_work()
        if not any(state.values()):
            return
        time.sleep(3)
    raise RuntimeError(f"Production still has active tasks or sessions: {state}")


def restart(writes: bool | None) -> dict:
    old = {service: pid(service) for service in SERVICES}
    systemctl("restart", *SERVICES)
    deadline = time.monotonic() + 55
    while time.monotonic() < deadline:
        try:
            state = service_state(writes)
            if all(state["pids"][service] != old[service] for service in SERVICES):
                return state
        except (OSError, ValueError, RuntimeError):
            pass
        time.sleep(1)
    raise RuntimeError("Production services did not come back healthy")


def snapshot(db) -> list[dict]:
    fields = (CloudAccount.id, CloudAccount.cloud_type, CloudAccount.access_key, CloudAccount.secret_key)
    return [dict(row) for row in db.execute(select(*fields).order_by(CloudAccount.id)).mappings()]


def read_snapshot() -> list[dict]:
    with SessionLocal() as db:
        db.execute(text("SET TRANSACTION READ ONLY"))
        return snapshot(db)


def counts() -> dict:
    with SessionLocal() as db:
        db.execute(text("SET TRANSACTION READ ONLY"))
        return process_credentials(db)


def configure(writes: bool) -> None:
    replace(
        CONFIG,
        f"CLOUD_ACCOUNT_KEY_FILE={KEY}\nCLOUD_ACCOUNT_BOUND_WRITES={str(writes).lower()}\n".encode(),
        0o600,
    )


def provision() -> None:
    group = grp.getgrnam("opspilot").gr_gid
    if not KEY.parent.exists():
        KEY.parent.mkdir(mode=0o750)
        os.chown(KEY.parent, 0, group)
    RECOVERY.parent.mkdir(mode=0o700, parents=True)
    key_material = os.urandom(32)
    write_new(KEY, key_material, 0o640, group)
    write_new(RECOVERY, key_material, 0o600)
    require(hmac.compare_digest(load_cloud_credential_key(str(KEY)), RECOVERY.read_bytes()), "Key recovery check failed")
    configure(False)
    for path in DROP_INS:
        path.parent.mkdir(mode=0o755, exist_ok=True)
        write_new(path, f"[Service]\nEnvironmentFile={CONFIG}\n".encode(), 0o644)
    systemctl("daemon-reload")
    settings.cloud_account_key_file = str(KEY)


def convert(target: str, *, require_snapshot: bool = False) -> dict:
    with SessionLocal.begin() as db:
        db.execute(text("SET LOCAL lock_timeout = '5s'"))
        db.execute(text("SET LOCAL statement_timeout = '30s'"))
        db.execute(select(CloudAccount.id).order_by(CloudAccount.id).with_for_update()).all()
        before = snapshot(db)
        if require_snapshot:
            require(before == json.loads(SNAPSHOT.read_bytes()), "Account credentials changed after the backup")
        report = process_credentials(db, target)
        db.flush()
        after = snapshot(db)
        require([row["id"] for row in before] == [row["id"] for row in after], "Cloud accounts changed during conversion")
        for old, new in zip(before, after, strict=True):
            for field in FIELDS:
                identity = old["id"], old["cloud_type"], field
                original = read_cloud_credential(old[field], *identity)
                current = read_cloud_credential(new[field], *identity)
                require(hmac.compare_digest(original.encode(), current.encode()), "Credential plaintext changed during conversion")
        return report


def service_user_check(writes: bool) -> dict:
    executable = PROJECT / "backend/venv/release-20261102/bin/python"
    state = os.environ | {
        "CLOUD_ACCOUNT_KEY_FILE": str(KEY), "CLOUD_ACCOUNT_BOUND_WRITES": str(writes).lower(),
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    check = subprocess.run(
        ["runuser", "-u", "opspilot", "--", str(executable), "-m", "scripts.cloud_credential_encryption"],
        cwd=PROJECT / "backend", env=state, capture_output=True, text=True, timeout=15,
    )
    require(check.returncode == 0, "Credential verification failed as the service user")
    return json.loads(check.stdout)


def cloud_checks() -> dict:
    with SessionLocal() as db:
        db.execute(text("SET TRANSACTION READ ONLY"))
        accounts = db.scalars(select(CloudAccount).order_by(CloudAccount.cloud_type)).all()
        providers = {account.cloud_type: provider_from_account(account, PROBE_REGIONS.get(account.cloud_type)) for account in accounts}
    results = {}
    logging.disable(logging.CRITICAL)
    for name, provider in providers.items():
        signal.alarm(25)
        try:
            results[name] = bool(provider.test_connection().success)
        except Exception:
            results[name] = False
        finally:
            signal.alarm(0)
    if "aliyun" in providers:
        signal.alarm(25)
        try:
            results["aliyun_billing"] = bool(providers["aliyun"].get_monthly_cost().supported)
        except Exception:
            results["aliyun_billing"] = False
        finally:
            signal.alarm(0)
    return results


def alarm_handler(*_args) -> None:
    raise TimeoutError("Cloud verification timed out")


def rollback(verification: dict | None = None) -> dict:
    settings.cloud_account_key_file = str(KEY)
    configure(False)
    state = restart(False)
    result = counts()
    if result["bound"]:
        convert("legacy_encrypted")
    verified = service_user_check(False)
    require(verified["bound"] == 0, "Bound credentials remain after rollback")
    return {"services": state, "credentials": verified, "cloud_before": verification}


def preflight() -> dict:
    require(settings.app_env == "production" and settings.postgres_host in {"localhost", "127.0.0.1"}, "Expected native production database")
    state = service_state()
    result = counts()
    require(result["accounts"] > 0 and result["legacy_encrypted"] == 2 * result["accounts"], "Expected encrypted legacy credentials")
    return {"services": state, "credentials": result, "active": active_work()}


def publish() -> None:
    for path in (RECEIPT, SNAPSHOT, KEY, RECOVERY, CONFIG, *DROP_INS):
        require(not path.exists(), f"Release destination already exists: {path.name}")
    report = {"release_id": HERE.name, "started_at": now(), "deployment_complete": False, **preflight()}
    print(json.dumps(report), flush=True)
    cloud_before = cloud_checks()
    report["cloud_before"] = cloud_before
    print("Cloud read checks before migration", json.dumps(cloud_before), flush=True)
    require(all(cloud_before.values()), "Cloud read checks failed before production changes")
    wait_idle()
    BACKUP.mkdir(mode=0o700)
    before = read_snapshot()
    require(all(row[field].startswith(LEGACY_PREFIX) for row in before for field in FIELDS), "Legacy encrypted backup check failed")
    write_new(SNAPSHOT, json.dumps(before).encode(), 0o600)
    report["backup_sha256"] = hashlib.sha256(SNAPSHOT.read_bytes()).hexdigest()
    report["backup_directory"] = str(BACKUP)
    record(report)
    restart_started = False
    try:
        provision()
        require(service_user_check(False) == report["credentials"], "Service user cannot read expected legacy credentials")
        wait_idle()
        restart_started = True
        report["compatibility"] = restart(False)
        print("API and scheduler can read both formats", flush=True)
        wait_idle()
        configure(True)
        report["services"] = restart(True)
        report["migration"] = convert("bound", require_snapshot=True)
        verify = service_user_check(True)
        require(verify["bound"] == 2 * verify["accounts"] and not verify["legacy_encrypted"], "Stored credentials were not all migrated")
        report["credentials"] = verify
        report["cloud_after"] = cloud_checks()
        require(all(report["cloud_after"].values()), "Cloud read checks failed after conversion")
        report["services"] = service_state(True)
        report["deployment_complete"] = True
        report["published_at"] = now()
        record(report)
        print("Activated", json.dumps({"credentials": verify, "cloud_checks": report["cloud_after"]}), flush=True)
    except Exception as exc:
        report["failed_at"] = now()
        report["failure"] = type(exc).__name__
        if restart_started:
            report["rollback"] = rollback(cloud_before)
        record(report)
        raise


def main() -> None:
    signal.signal(signal.SIGALRM, alarm_handler)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("preflight", "publish", "rollback"))
    args = parser.parse_args()
    if args.action == "preflight":
        print(json.dumps(preflight()))
    elif args.action == "publish":
        publish()
    else:
        report = json.loads(RECEIPT.read_bytes())
        require(report["deployment_complete"], "There is no completed release to roll back")
        wait_idle()
        report["rollback"] = rollback()
        report["deployment_complete"] = False
        report["rolled_back_at"] = now()
        record(report)
        print("Legacy credentials restored and production verified")


if __name__ == "__main__":
    main()
