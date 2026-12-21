"""Controlled Helm CLI runner with ephemeral, least-exposure credentials."""
from __future__ import annotations

import asyncio
import base64
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
from typing import Any
from urllib.parse import urlsplit

import yaml

from app.core.config import settings
from app.core.exceptions import AppException
from app.core.crypto import decrypt
from app.models.k8s import K8sCluster
from app.services.k8s_service import K8sService


class HelmCommandError(RuntimeError):
    def __init__(self, message: str, *, return_code: int | None = None):
        super().__init__(message)
        self.return_code = return_code


class HelmRunner:
    MAX_OUTPUT_BYTES = 2 * 1024 * 1024
    ATOMIC_ROLLBACK_GRACE_SECONDS = 120

    @staticmethod
    def binary() -> Path | None:
        configured = Path(settings.helm_binary_path).expanduser()
        if configured.is_absolute():
            candidate = configured
        elif configured.parent != Path("."):
            candidate = Path(__file__).resolve().parents[2] / configured
        else:
            found = shutil.which(str(configured))
            candidate = Path(found) if found else Path(__file__).resolve().parents[2] / configured
        return candidate.resolve() if candidate.exists() and os.access(candidate, os.X_OK) else None

    @classmethod
    def availability(cls) -> dict[str, Any]:
        binary = cls.binary()
        return {
            "available": binary is not None,
            "binary": str(binary) if binary else None,
            "reason": None if binary else "受控Helm Runner尚未安装",
        }

    @staticmethod
    def _validate_chart(chart: str) -> str:
        chart = (chart or "").strip()
        if not chart or chart.startswith("-") or any(ord(char) < 32 for char in chart):
            raise AppException("Helm Chart引用不合法", status_code=422)
        try:
            parsed = urlsplit(chart) if "://" in chart else None
        except ValueError as exc:
            raise AppException("Helm Chart引用不合法", status_code=422) from exc
        if parsed and (parsed.username or parsed.password):
            raise AppException("Chart URL禁止包含内嵌凭据", status_code=422)
        if parsed and parsed.scheme not in {"https", "oci"}:
            raise AppException("Helm Chart URL仅支持HTTPS或OCI", status_code=422)
        if not parsed:
            # A chart may be a repository name (repo/chart) or a chart name
            # used with --repo. Backend-local paths are forbidden because they
            # could expose arbitrary readable files to a Kubernetes operator.
            if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*(?:/[A-Za-z0-9][A-Za-z0-9._-]*)?", chart):
                raise AppException("Helm Chart仅支持仓库引用、Chart名称或远程URL", status_code=422)
        return chart

    @staticmethod
    def _remote_origin(url: str, *, allow_path: bool) -> str:
        if any(ord(char) <= 32 or ord(char) == 127 for char in url):
            raise AppException("Chart来源URL不合法", status_code=422)
        try:
            parsed = urlsplit(url)
            port = parsed.port
            host = parsed.hostname
        except ValueError as exc:
            raise AppException("Chart来源URL不合法", status_code=422) from exc
        if (
            parsed.scheme not in {"https", "oci"} or not host
            or parsed.username or parsed.password or parsed.query or parsed.fragment
            or port == 0 or (not allow_path and parsed.path not in {"", "/"})
        ):
            raise AppException("Chart来源必须是无凭据的HTTPS或OCI地址", status_code=422)
        return f"{parsed.scheme}://{host.lower().rstrip('.')}:{port or 443}"

    @classmethod
    def _authorize_remote_source(cls, url: str) -> None:
        approved = {
            cls._remote_origin(value, allow_path=False)
            for value in settings.helm_allowed_repository_origins.split(",") if value.strip()
        }
        if cls._remote_origin(url, allow_path=True) not in approved:
            raise AppException("Chart来源未列入受控仓库", status_code=403)

    @classmethod
    def _validate_repository(cls, repository_url: str | None) -> str | None:
        if not repository_url:
            return None
        try:
            parsed = urlsplit(repository_url.strip())
        except ValueError as exc:
            raise AppException("Chart仓库URL不合法", status_code=422) from exc
        if parsed.scheme != "https" or not parsed.netloc or parsed.username or parsed.password:
            raise AppException("Chart仓库URL不合法或包含内嵌凭据", status_code=422)
        cls._authorize_remote_source(repository_url)
        return repository_url.strip()

    @staticmethod
    def _write_private(path: Path, content: str) -> None:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            os.write(descriptor, content.encode("utf-8"))
        finally:
            os.close(descriptor)

    @classmethod
    def _kubeconfig(cls, cluster: K8sCluster) -> str:
        headers = K8sService._k8s_headers(cluster)
        cluster_config: dict[str, Any] = {"server": cluster.api_server.rstrip("/")}
        if not cluster.verify_tls:
            cluster_config["insecure-skip-tls-verify"] = True
        elif cluster.ca_cert:
            cluster_config["certificate-authority-data"] = base64.b64encode(cluster.ca_cert.encode()).decode()
        if (cluster.auth_type or "token") == "client_certificate":
            cert = decrypt(cluster.client_cert) or ""
            key = decrypt(cluster.client_key) or ""
            user_config = {
                "client-certificate-data": base64.b64encode(cert.encode()).decode(),
                "client-key-data": base64.b64encode(key.encode()).decode(),
            }
        else:
            token = headers["Authorization"].removeprefix("Bearer ").strip()
            user_config = {"token": token}
        return yaml.safe_dump({
            "apiVersion": "v1",
            "kind": "Config",
            "clusters": [{"name": "target", "cluster": cluster_config}],
            "users": [{"name": "opspilot", "user": user_config}],
            "contexts": [{"name": "opspilot", "context": {"cluster": "target", "user": "opspilot"}}],
            "current-context": "opspilot",
        }, sort_keys=False)

    @classmethod
    async def _execute(
        cls,
        cluster: K8sCluster,
        args: list[str],
        *,
        values: dict[str, Any] | None = None,
        timeout_seconds: int | None = None,
    ) -> str:
        binary = cls.binary()
        if binary is None:
            raise AppException("受控Helm Runner不可用，请先安装Helm CLI", status_code=503, code="helm_runner_unavailable")
        # Helm's --timeout bounds the Kubernetes wait phase. With --atomic it
        # may still need time to roll back hooks and resources after that
        # deadline. Killing the process after only 15 seconds can interrupt
        # the rollback and leave orphaned resources with no release record.
        timeout = (
            min(timeout_seconds or settings.helm_operation_timeout_seconds, 1800)
            + cls.ATOMIC_ROLLBACK_GRACE_SECONDS
        )
        with tempfile.TemporaryDirectory(prefix="opspilot-helm-") as temporary:
            root = Path(temporary)
            os.chmod(root, 0o700)
            kubeconfig = root / "kubeconfig.yaml"
            cls._write_private(kubeconfig, cls._kubeconfig(cluster))
            command = [str(binary), *args, "--kubeconfig", str(kubeconfig)]
            if values:
                serialized = yaml.safe_dump(values, allow_unicode=True, sort_keys=True)
                if len(serialized.encode()) > 1024 * 1024:
                    raise AppException("Helm Values超过1MiB限制", status_code=413)
                values_path = root / "values.yaml"
                cls._write_private(values_path, serialized)
                command.extend(["--values", str(values_path)])

            env = {
                "HOME": temporary,
                "PATH": "/usr/local/bin:/usr/bin:/bin",
                "LANG": os.environ.get("LANG", "C.UTF-8"),
                "HELM_CACHE_HOME": str(root / "cache"),
                "HELM_CONFIG_HOME": str(root / "config"),
                "HELM_DATA_HOME": str(root / "data"),
                "HELM_PLUGINS": str(root / "plugins"),
            }
            # A privileged Helm subprocess must not inherit an ambient proxy
            # that can route approved hostnames through an unexpected network.
            for name in ("SSL_CERT_FILE", "REQUESTS_CA_BUNDLE"):
                if os.environ.get(name):
                    env[name] = os.environ[name]
            process = await asyncio.create_subprocess_exec(
                *command,
                stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                env=env,
            )
            try:
                stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=timeout)
            except asyncio.TimeoutError as exc:
                process.kill()
                await process.wait()
                raise HelmCommandError("Helm操作超时") from exc
            if len(stdout) > cls.MAX_OUTPUT_BYTES or len(stderr) > cls.MAX_OUTPUT_BYTES:
                raise HelmCommandError("Helm输出超过2MiB安全限制", return_code=process.returncode)
            if process.returncode != 0:
                message = (stderr or stdout).decode("utf-8", errors="replace").strip()
                message = message.replace(str(root), "<temporary>")[:4000]
                raise HelmCommandError(message or f"Helm退出码{process.returncode}", return_code=process.returncode)
            return stdout.decode("utf-8", errors="replace")

    @classmethod
    async def version(cls) -> str | None:
        binary = cls.binary()
        if binary is None:
            return None
        process = await asyncio.create_subprocess_exec(
            str(binary), "version", "--short",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
            env={"HOME": "/tmp", "PATH": "/usr/local/bin:/usr/bin:/bin"},
        )
        stdout, _ = await process.communicate()
        return stdout.decode(errors="replace").strip() if process.returncode == 0 else None

    @classmethod
    async def list_releases(cls, cluster: K8sCluster, namespace: str | None = None) -> dict[str, Any]:
        args = ["list", "--all", "--output", "json"]
        args.extend(["--namespace", namespace] if namespace else ["--all-namespaces"])
        output = await cls._execute(cluster, args, timeout_seconds=60)
        items = json.loads(output or "[]")
        return {
            "items": [{
                "name": item.get("name"),
                "namespace": item.get("namespace"),
                "revision": int(item.get("revision") or 0),
                "status": item.get("status") or "unknown",
                "chart": item.get("chart"),
                "app_version": item.get("app_version"),
                "updated_at": item.get("updated"),
                "source": "helm-cli",
            } for item in items],
            "source": "live",
            "driver": "secret",
            "management_available": True,
            "management_reason": None,
        }

    @classmethod
    async def history(cls, cluster: K8sCluster, namespace: str, release: str) -> list[dict[str, Any]]:
        output = await cls._execute(cluster, ["history", release, "--namespace", namespace, "--output", "json"], timeout_seconds=60)
        items = json.loads(output or "[]")
        return [{**item, "created_at": item.get("updated")} for item in items]

    @classmethod
    async def values(cls, cluster: K8sCluster, namespace: str, release: str) -> dict[str, Any]:
        output = await cls._execute(cluster, ["get", "values", release, "--namespace", namespace, "--all", "--output", "json"], timeout_seconds=60)
        value = json.loads(output or "{}")
        return value if isinstance(value, dict) else {}

    @classmethod
    async def install(cls, cluster: K8sCluster, body) -> None:
        chart = cls._validate_chart(body.chart)
        if "://" in chart:
            cls._authorize_remote_source(chart)
        args = ["install", body.release_name, chart, "--namespace", body.namespace, "--timeout", f"{body.timeout_seconds}s"]
        if body.version: args.extend(["--version", body.version])
        repository = cls._validate_repository(body.repository_url)
        if repository: args.extend(["--repo", repository])
        if body.disable_openapi_validation: args.append("--disable-openapi-validation")
        if body.create_namespace: args.append("--create-namespace")
        if body.wait: args.append("--wait")
        if body.atomic and not body.dry_run: args.append("--atomic")
        if body.dry_run: args.extend(["--dry-run=server", "--hide-secret"])
        await cls._execute(cluster, args, values=body.values, timeout_seconds=body.timeout_seconds)

    @classmethod
    async def upgrade(cls, cluster: K8sCluster, namespace: str, release: str, body) -> None:
        chart = cls._validate_chart(body.chart)
        if "://" in chart:
            cls._authorize_remote_source(chart)
        args = ["upgrade", release, chart, "--namespace", namespace, "--timeout", f"{body.timeout_seconds}s"]
        if body.version: args.extend(["--version", body.version])
        repository = cls._validate_repository(body.repository_url)
        if repository: args.extend(["--repo", repository])
        if body.disable_openapi_validation: args.append("--disable-openapi-validation")
        if body.skip_hooks: args.append("--no-hooks")
        if body.reuse_values: args.append("--reuse-values")
        if body.wait: args.append("--wait")
        if body.atomic and not body.dry_run: args.append("--atomic")
        if body.dry_run: args.extend(["--dry-run=server", "--hide-secret"])
        await cls._execute(cluster, args, values=body.values, timeout_seconds=body.timeout_seconds)

    @classmethod
    async def rollback(cls, cluster: K8sCluster, namespace: str, release: str, body) -> None:
        args = ["rollback", release, str(body.revision), "--namespace", namespace, "--timeout", f"{body.timeout_seconds}s"]
        if body.wait: args.append("--wait")
        if body.dry_run: args.append("--dry-run")
        await cls._execute(cluster, args, timeout_seconds=body.timeout_seconds)

    @classmethod
    async def uninstall(cls, cluster: K8sCluster, namespace: str, release: str, body) -> None:
        args = ["uninstall", release, "--namespace", namespace, "--timeout", f"{body.timeout_seconds}s"]
        if body.keep_history: args.append("--keep-history")
        if body.wait: args.append("--wait")
        await cls._execute(cluster, args, timeout_seconds=body.timeout_seconds)
