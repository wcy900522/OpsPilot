"""Kubernetes cluster management service."""
import base64
import binascii
import hashlib
import ipaddress
import json
import os
import tempfile
import time
from typing import Any, Optional, List
from datetime import datetime, timezone
import ssl
from urllib.parse import urlparse

import httpx
import yaml
from cryptography import x509
from sqlalchemy import false, select, func, or_
from sqlalchemy.orm import Session

from app.models.k8s import (
    ArgoCDApplication,
    K8sCluster,
    K8sDeployment,
    K8sIngressResource,
    K8sNamespace,
    K8sServiceResource,
)
from app.models.helm_management import HelmRelease
from app.core.exceptions import AppException
from app.core.config import settings
from app.core.crypto import encrypt, decrypt


class K8sService:
    """Service for Kubernetes cluster management."""

    @staticmethod
    def _validate_api_server(value: str) -> str:
        parsed = urlparse((value or "").strip())
        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
        ):
            raise AppException(
                "Kubernetes API Server必须是无内嵌凭据、无查询参数的HTTPS地址",
                status_code=422,
            )
        K8sService._validate_api_target(parsed.hostname)
        return value.rstrip("/")

    @staticmethod
    def _validate_api_target(hostname: str) -> None:
        allowed = [value.strip().lower().rstrip(".") for value in settings.kubernetes_api_allowed_targets.split(",") if value.strip()]
        if not allowed and settings.app_env.lower() in {"dev", "development", "local", "test", "testing", "ci"}:
            return
        if not allowed:
            raise AppException("Kubernetes API 地址未配置允许目标白名单", status_code=422)
        host = hostname.lower().rstrip(".")
        if host in allowed:
            return
        try:
            address = ipaddress.ip_address(host)
        except ValueError:
            raise AppException("Kubernetes API 主机名不在允许目标白名单中", status_code=422)
        for target in allowed:
            try:
                if address in ipaddress.ip_network(target, strict=False):
                    return
            except ValueError:
                continue
        raise AppException("Kubernetes API 地址不在允许 CIDR 白名单中", status_code=422)

    @staticmethod
    def _k8s_headers(cluster: K8sCluster) -> dict[str, str]:
        if (cluster.auth_type or "token") == "client_certificate":
            if not decrypt(cluster.client_cert) or not decrypt(cluster.client_key):
                raise AppException(
                    "K8S客户端证书或私钥未配置",
                    status_code=401,
                    code="k8s_client_certificate_missing",
                )
            return {"Accept": "application/json"}
        token = (decrypt(cluster.token) or "").strip()
        if not token:
            raise AppException(
                "K8S访问Token未配置",
                status_code=401,
                code="k8s_token_missing",
            )
        raw_token = token[7:].strip() if token.lower().startswith("bearer ") else token
        authorization = token if token.lower().startswith("bearer ") else f"Bearer {token}"
        K8sService._validate_token_expiry(raw_token)
        return {"Authorization": authorization, "Accept": "application/json"}

    @staticmethod
    def _validate_token_expiry(token: str) -> None:
        """Fail early with a useful message when a JWT has already expired.

        The payload is decoded only to provide diagnostics. Kubernetes remains
        responsible for signature, issuer and audience validation.
        """
        parts = token.split(".")
        if len(parts) != 3:
            return
        try:
            payload = json.loads(
                base64.urlsafe_b64decode(parts[1] + "=" * (-len(parts[1]) % 4))
            )
            expires_at = int(payload.get("exp"))
        except (TypeError, ValueError, json.JSONDecodeError):
            return
        if expires_at > time.time():
            return
        expired_text = datetime.fromtimestamp(
            expires_at,
            tz=timezone.utc,
        ).astimezone().strftime("%Y-%m-%d %H:%M:%S %Z")
        raise AppException(
            f"K8S访问Token已过期（{expired_text}），请更新集群Token",
            status_code=401,
            code="k8s_token_expired",
        )

    @staticmethod
    def _raise_for_k8s_status(response: httpx.Response) -> None:
        if response.status_code == 401:
            raise AppException(
                "K8S访问凭据无效或已过期，请更新集群凭据",
                status_code=401,
                code="k8s_credential_unauthorized",
            )
        if response.status_code == 403:
            raise AppException(
                "K8S访问凭据权限不足，请检查用户或ServiceAccount的RBAC授权",
                status_code=403,
                code="k8s_credential_forbidden",
            )
        response.raise_for_status()

    @staticmethod
    def _k8s_verify(cluster: K8sCluster) -> ssl.SSLContext | bool:
        auth_type = cluster.auth_type or "token"
        if auth_type != "client_certificate":
            if cluster.verify_tls is False:
                return False
            if cluster.ca_cert:
                return ssl.create_default_context(cadata=cluster.ca_cert)
            return True

        context = (
            ssl.create_default_context(cadata=cluster.ca_cert) if cluster.verify_tls and cluster.ca_cert
            else ssl.create_default_context() if cluster.verify_tls
            else ssl._create_unverified_context()  # noqa: SLF001 - explicit operator setting
        )
        cert_pem = decrypt(cluster.client_cert)
        key_pem = decrypt(cluster.client_key)
        if not cert_pem or not key_pem:
            raise AppException("K8S客户端证书或私钥未配置", status_code=401, code="k8s_client_certificate_missing")
        cert_path = key_path = None
        try:
            with tempfile.NamedTemporaryFile("w", prefix="opspilot-k8s-cert-", delete=False) as cert_file:
                cert_path = cert_file.name
                cert_file.write(cert_pem)
            with tempfile.NamedTemporaryFile("w", prefix="opspilot-k8s-key-", delete=False) as key_file:
                key_path = key_file.name
                key_file.write(key_pem)
            os.chmod(cert_path, 0o600)
            os.chmod(key_path, 0o600)
            context.load_cert_chain(cert_path, key_path)
        except (ssl.SSLError, ValueError) as exc:
            raise AppException("K8S客户端证书或私钥无效", status_code=422, code="k8s_client_certificate_invalid") from exc
        finally:
            for path in (cert_path, key_path):
                if path:
                    try:
                        os.unlink(path)
                    except FileNotFoundError:
                        pass
        return context

    @staticmethod
    def _credential_metadata(
        auth_type: str,
        *,
        token: str | None = None,
        client_cert: str | None = None,
    ) -> tuple[str, datetime | None]:
        value = token if auth_type == "token" else client_cert
        if not value:
            raise AppException("集群凭据未配置", status_code=422, code="k8s_credential_missing")
        fingerprint = hashlib.sha256(value.encode("utf-8")).hexdigest()
        expires_at: datetime | None = None
        if auth_type == "token":
            raw = value[7:].strip() if value.lower().startswith("bearer ") else value
            parts = raw.split(".")
            if len(parts) == 3:
                try:
                    payload = json.loads(base64.urlsafe_b64decode(parts[1] + "=" * (-len(parts[1]) % 4)))
                    expires_at = datetime.fromtimestamp(int(payload.get("exp")), tz=timezone.utc)
                except (TypeError, ValueError, json.JSONDecodeError, binascii.Error):
                    pass
        else:
            try:
                certificate = x509.load_pem_x509_certificate(value.encode("utf-8"))
                expires_at = certificate.not_valid_after_utc
            except ValueError as exc:
                raise AppException("K8S客户端证书格式无效", status_code=422, code="k8s_client_certificate_invalid") from exc
        return fingerprint, expires_at

    @staticmethod
    def credential_status(cluster: K8sCluster) -> dict[str, Any]:
        auth_type = cluster.auth_type or "token"
        now = datetime.now(timezone.utc)
        expires_at = cluster.credential_expires_at
        if expires_at and expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        remaining = int((expires_at - now).total_seconds()) if expires_at else None
        rotation_status = (
            "unknown" if remaining is None
            else "expired" if remaining <= 0
            else "expiring" if remaining <= 7 * 86400
            else "healthy"
        )
        return {
            "auth_type": auth_type,
            "configured": bool(cluster.token) if auth_type == "token" else bool(cluster.client_cert and cluster.client_key),
            "fingerprint": cluster.credential_fingerprint,
            "expires_at": expires_at.isoformat() if expires_at else None,
            "expires_in_seconds": remaining,
            "rotation_status": rotation_status,
            "last_rotated_at": cluster.credential_last_rotated_at.isoformat() if cluster.credential_last_rotated_at else None,
            "verify_tls": cluster.verify_tls,
            "custom_ca": bool(cluster.ca_cert),
        }

    @staticmethod
    def parse_kubeconfig(kubeconfig: str, *, context_name: str | None = None) -> dict[str, Any]:
        try:
            payload = yaml.safe_load(kubeconfig)
        except yaml.YAMLError as exc:
            raise AppException("Kubeconfig YAML格式无效", status_code=422) from exc
        if not isinstance(payload, dict) or payload.get("kind") not in {None, "Config"}:
            raise AppException("Kubeconfig结构无效", status_code=422)
        contexts = {item.get("name"): item.get("context") or {} for item in payload.get("contexts") or []}
        selected_name = context_name or payload.get("current-context")
        selected = contexts.get(selected_name)
        if not selected:
            raise AppException("Kubeconfig未找到指定Context", status_code=422)
        clusters = {item.get("name"): item.get("cluster") or {} for item in payload.get("clusters") or []}
        users = {item.get("name"): item.get("user") or {} for item in payload.get("users") or []}
        cluster_data = clusters.get(selected.get("cluster"))
        user_data = users.get(selected.get("user"))
        if not cluster_data or not user_data:
            raise AppException("Kubeconfig的Cluster或User引用无效", status_code=422)
        if user_data.get("exec") or user_data.get("auth-provider"):
            raise AppException(
                "安全策略禁止导入exec/auth-provider凭据，请改用Token或内嵌客户端证书",
                status_code=422,
                code="k8s_kubeconfig_dynamic_auth_unsupported",
            )
        forbidden_files = (
            cluster_data.get("certificate-authority"), user_data.get("tokenFile"),
            user_data.get("client-certificate"), user_data.get("client-key"),
        )
        if any(forbidden_files):
            raise AppException("Kubeconfig禁止引用服务端本地文件，请使用内嵌data字段", status_code=422)

        server = str(cluster_data.get("server") or "").strip()
        parsed = urlparse(server)
        if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password or parsed.fragment:
            raise AppException("Kubeconfig API Server必须是无用户信息的HTTPS地址", status_code=422)

        def decode_data(value: str | None, label: str) -> str | None:
            if not value:
                return None
            try:
                decoded = base64.b64decode(value, validate=True)
                if len(decoded) > 65536:
                    raise ValueError("too large")
                return decoded.decode("utf-8")
            except (ValueError, UnicodeDecodeError, binascii.Error) as exc:
                raise AppException(f"Kubeconfig {label}内嵌数据无效", status_code=422) from exc

        ca_cert = decode_data(cluster_data.get("certificate-authority-data"), "CA")
        token = str(user_data.get("token") or "").strip() or None
        client_cert = decode_data(user_data.get("client-certificate-data"), "客户端证书")
        client_key = decode_data(user_data.get("client-key-data"), "客户端私钥")
        if token:
            auth_type = "token"
        elif client_cert and client_key:
            auth_type = "client_certificate"
        else:
            raise AppException("Kubeconfig未包含可用Token或内嵌客户端证书", status_code=422)
        return {
            "api_server": server,
            "auth_type": auth_type,
            "token": token,
            "client_cert": client_cert,
            "client_key": client_key,
            "ca_cert": ca_cert,
            "verify_tls": not bool(cluster_data.get("insecure-skip-tls-verify")),
            "context": selected_name,
            "default_namespace": selected.get("namespace") or "default",
        }

    @staticmethod
    async def test_connection(cluster: K8sCluster) -> dict[str, Any]:
        """Test a real Kubernetes API server by querying /version."""
        try:
            async with httpx.AsyncClient(timeout=10, verify=K8sService._k8s_verify(cluster)) as client:
                response = await client.get(
                    f"{cluster.api_server.rstrip('/')}/version",
                    headers=K8sService._k8s_headers(cluster),
                )
                K8sService._raise_for_k8s_status(response)
                data = response.json()
                permission_response = await client.get(
                    f"{cluster.api_server.rstrip('/')}/api/v1/namespaces",
                    params={"limit": 1},
                    headers=K8sService._k8s_headers(cluster),
                )
                K8sService._raise_for_k8s_status(permission_response)
                return {
                    "status": "active",
                    "version": data.get("gitVersion") or data.get("major"),
                }
        except AppException:
            raise
        except Exception as exc:  # noqa: BLE001
            raise AppException(f"K8S集群连接失败: {exc}", status_code=502) from exc

    @staticmethod
    async def _k8s_get(cluster: K8sCluster, path: str) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=30, verify=K8sService._k8s_verify(cluster)) as client:
            response = await client.get(
                f"{cluster.api_server.rstrip('/')}{path}",
                headers=K8sService._k8s_headers(cluster),
            )
            K8sService._raise_for_k8s_status(response)
            return response.json()

    @staticmethod
    async def sync_cluster_resources(db: Session, cluster_id: int) -> dict[str, int]:
        """Synchronize namespaces, deployments, services and ingresses from a real cluster."""
        cluster = K8sService.get_cluster(db, cluster_id)
        if not cluster:
            raise AppException("集群不存在", status_code=404)
        try:
            namespaces_payload = await K8sService._k8s_get(cluster, "/api/v1/namespaces")
            deployments_payload = await K8sService._k8s_get(cluster, "/apis/apps/v1/deployments")
            services_payload = await K8sService._k8s_get(cluster, "/api/v1/services")
            ingresses_payload = await K8sService._k8s_get(cluster, "/apis/networking.k8s.io/v1/ingresses")
        except Exception as exc:  # noqa: BLE001
            cluster.status = "error"
            cluster.last_sync_at = datetime.utcnow()
            db.commit()
            if isinstance(exc, AppException):
                raise
            raise AppException(f"K8S资源同步失败: {exc}", status_code=502) from exc

        namespace_count = 0
        for item in namespaces_payload.get("items", []):
            metadata = item.get("metadata") or {}
            name = metadata.get("name")
            if not name:
                continue
            K8sService.create_namespace(
                db,
                cluster_id=cluster_id,
                name=name,
                labels=metadata.get("labels") or {},
                status=(item.get("status") or {}).get("phase") or "Active",
                raw_data=item,
            )
            namespace_count += 1

        deployment_count = 0
        for item in deployments_payload.get("items", []):
            metadata = item.get("metadata") or {}
            spec = item.get("spec") or {}
            status = item.get("status") or {}
            containers = (((spec.get("template") or {}).get("spec") or {}).get("containers") or [])
            image = containers[0].get("image") if containers else None
            namespace = metadata.get("namespace") or "default"
            name = metadata.get("name")
            if not name:
                continue
            K8sService.create_deployment(
                db,
                cluster_id=cluster_id,
                namespace=namespace,
                name=name,
                image=image,
                replicas=spec.get("replicas"),
                ready_replicas=status.get("readyReplicas"),
                status="Running" if status.get("readyReplicas", 0) == spec.get("replicas", 0) else "Progressing",
                raw_data=item,
            )
            deployment_count += 1

        service_count = 0
        for item in services_payload.get("items", []):
            metadata = item.get("metadata") or {}
            spec = item.get("spec") or {}
            namespace = metadata.get("namespace") or "default"
            name = metadata.get("name")
            if not name:
                continue
            K8sService.create_service_resource(
                db,
                cluster_id=cluster_id,
                namespace=namespace,
                name=name,
                service_type=spec.get("type"),
                cluster_ip=spec.get("clusterIP"),
                external_ip=",".join(spec.get("externalIPs") or []) or None,
                ports=spec.get("ports") or [],
                selector=spec.get("selector") or {},
                status="Active",
                raw_data=item,
            )
            service_count += 1

        ingress_count = 0
        for item in ingresses_payload.get("items", []):
            metadata = item.get("metadata") or {}
            spec = item.get("spec") or {}
            status = item.get("status") or {}
            namespace = metadata.get("namespace") or "default"
            name = metadata.get("name")
            if not name:
                continue
            rules = spec.get("rules") or []
            lbs = ((status.get("loadBalancer") or {}).get("ingress") or [])
            address = ",".join(lb.get("ip") or lb.get("hostname") or "" for lb in lbs).strip(",") or None
            K8sService.create_ingress_resource(
                db,
                cluster_id=cluster_id,
                namespace=namespace,
                name=name,
                ingress_class=spec.get("ingressClassName"),
                hosts=[rule.get("host") for rule in rules if rule.get("host")],
                paths=[
                    {"host": rule.get("host"), "paths": (rule.get("http") or {}).get("paths") or []}
                    for rule in rules
                ],
                address=address,
                tls={"items": spec.get("tls") or []},
                status="Active",
                raw_data=item,
            )
            ingress_count += 1

        cluster.status = "active"
        cluster.last_sync_at = datetime.utcnow()
        db.commit()
        return {
            "namespaces": namespace_count,
            "deployments": deployment_count,
            "services": service_count,
            "ingresses": ingress_count,
        }

    @staticmethod
    def create_cluster(
        db: Session,
        name: str,
        api_server: str,
        token: str | None,
        auth_type: str = "token",
        client_cert: str | None = None,
        client_key: str | None = None,
        cluster_type: Optional[str] = None,
        ca_cert: Optional[str] = None,
        verify_tls: bool = True,
        namespace_filter: Optional[dict] = None,
        environment_id: Optional[int] = None,
        cloud_account_id: Optional[int] = None,
        discovery_enabled: bool = True,
        discovery_interval_minutes: int = 360,
        discovery_timeout_seconds: int = 300,
        discovery_maintenance_start: str | None = None,
        discovery_maintenance_end: str | None = None,
    ) -> K8sCluster:
        """Create a new Kubernetes cluster."""
        existing = db.scalar(select(K8sCluster).where(K8sCluster.name == name))
        if existing:
            raise AppException("集群名称已存在", status_code=409)

        if auth_type == "token" and not token:
            raise AppException("Token认证必须提供Token", status_code=422)
        if auth_type == "client_certificate" and (not client_cert or not client_key):
            raise AppException("客户端证书认证必须同时提供证书和私钥", status_code=422)
        fingerprint, expires_at = K8sService._credential_metadata(
            auth_type,
            token=token,
            client_cert=client_cert,
        )
        cluster = K8sCluster(
            name=name,
            api_server=K8sService._validate_api_server(api_server),
            auth_type=auth_type,
            token=encrypt(token) if auth_type == "token" else None,
            client_cert=encrypt(client_cert) if auth_type == "client_certificate" else None,
            client_key=encrypt(client_key) if auth_type == "client_certificate" else None,
            credential_fingerprint=fingerprint,
            credential_expires_at=expires_at,
            credential_last_rotated_at=datetime.now(timezone.utc),
            cluster_type=cluster_type or "generic",
            ca_cert=ca_cert,
            verify_tls=verify_tls,
            namespace_filter=namespace_filter,
            environment_id=environment_id,
            cloud_account_id=cloud_account_id,
            discovery_enabled=discovery_enabled,
            discovery_interval_minutes=discovery_interval_minutes,
            discovery_timeout_seconds=discovery_timeout_seconds,
            discovery_maintenance_start=discovery_maintenance_start,
            discovery_maintenance_end=discovery_maintenance_end,
            status="unknown",
        )
        db.add(cluster)
        db.commit()
        db.refresh(cluster)
        return cluster

    @staticmethod
    def get_cluster(db: Session, cluster_id: int) -> Optional[K8sCluster]:
        """Get cluster by ID."""
        return db.scalar(select(K8sCluster).where(K8sCluster.id == cluster_id))

    @staticmethod
    def list_clusters(
        db: Session,
        skip: int = 0,
        limit: int = 100,
        environment_id: Optional[int] = None,
        cluster_ids: set[int] | None = None,
    ) -> tuple[List[K8sCluster], int]:
        """List clusters with optional filtering."""
        query = select(K8sCluster)
        if environment_id:
            query = query.where(K8sCluster.environment_id == environment_id)
        if cluster_ids is not None:
            query = query.where(K8sCluster.id.in_(cluster_ids) if cluster_ids else false())

        total = db.execute(select(func.count()).select_from(query.subquery())).scalar_one()
        clusters = db.scalars(query.order_by(K8sCluster.updated_at.desc(), K8sCluster.id.desc()).offset(skip).limit(limit)).all()
        return clusters, total

    @staticmethod
    def update_cluster(
        db: Session,
        cluster_id: int,
        **kwargs,
    ) -> K8sCluster:
        """Update cluster details."""
        cluster = K8sService.get_cluster(db, cluster_id)
        if not cluster:
            raise AppException("集群不存在", status_code=404)

        allowed_fields = {
            "name",
            "api_server",
            "token",
            "auth_type",
            "client_cert",
            "client_key",
            "cluster_type",
            "ca_cert",
            "verify_tls",
            "namespace_filter",
            "environment_id",
            "cloud_account_id",
            "status",
            "discovery_enabled",
            "discovery_interval_minutes",
            "discovery_timeout_seconds",
            "discovery_maintenance_start",
            "discovery_maintenance_end",
        }
        requested_auth_type = kwargs.get("auth_type") or cluster.auth_type or "token"
        if kwargs.get("api_server"):
            kwargs["api_server"] = K8sService._validate_api_server(kwargs["api_server"])
        credential_changed = any(kwargs.get(key) for key in ("token", "client_cert", "client_key"))
        if kwargs.get("auth_type") and kwargs["auth_type"] != cluster.auth_type:
            credential_changed = True
        if credential_changed:
            plain_token = kwargs.get("token") or (decrypt(cluster.token) if requested_auth_type == "token" else None)
            plain_cert = kwargs.get("client_cert") or (decrypt(cluster.client_cert) if requested_auth_type == "client_certificate" else None)
            plain_key = kwargs.get("client_key") or (decrypt(cluster.client_key) if requested_auth_type == "client_certificate" else None)
            if requested_auth_type == "token" and not plain_token:
                raise AppException("Token认证必须提供Token", status_code=422)
            if requested_auth_type == "client_certificate" and (not plain_cert or not plain_key):
                raise AppException("客户端证书认证必须同时提供证书和私钥", status_code=422)
            fingerprint, expires_at = K8sService._credential_metadata(
                requested_auth_type, token=plain_token, client_cert=plain_cert
            )
            kwargs.update({
                "auth_type": requested_auth_type,
                "token": plain_token if requested_auth_type == "token" else None,
                "client_cert": plain_cert if requested_auth_type == "client_certificate" else None,
                "client_key": plain_key if requested_auth_type == "client_certificate" else None,
            })
            cluster.credential_fingerprint = fingerprint
            cluster.credential_expires_at = expires_at
            cluster.credential_last_rotated_at = datetime.now(timezone.utc)

        for key, value in kwargs.items():
            if key in allowed_fields and (
                value is not None
                or key in {"discovery_maintenance_start", "discovery_maintenance_end"}
            ):
                if key == "name":
                    existing = db.scalar(
                        select(K8sCluster).where(K8sCluster.name == value, K8sCluster.id != cluster_id)
                    )
                    if existing:
                        raise AppException("集群名称已存在", status_code=409)
                if key in {"token", "client_cert", "client_key"}:
                    value = encrypt(value)
                setattr(cluster, key, value)
        if credential_changed:
            if requested_auth_type == "token":
                cluster.client_cert = None
                cluster.client_key = None
            else:
                cluster.token = None

        db.commit()
        db.refresh(cluster)
        return cluster

    # Namespace operations
    @staticmethod
    def create_namespace(
        db: Session,
        cluster_id: int,
        name: str,
        labels: Optional[dict[str, str]] = None,
        status: Optional[str] = None,
        raw_data: Optional[dict] = None,
    ) -> K8sNamespace:
        """Create or update a persisted Kubernetes Namespace record."""
        if not K8sService.get_cluster(db, cluster_id):
            raise AppException("集群不存在", status_code=404)
        namespace = db.scalar(
            select(K8sNamespace).where(
                K8sNamespace.cluster_id == cluster_id,
                K8sNamespace.name == name,
            )
        )
        if namespace:
            namespace.labels = labels if labels is not None else namespace.labels
            namespace.status = status or namespace.status
            namespace.raw_data = raw_data if raw_data is not None else namespace.raw_data
        else:
            namespace = K8sNamespace(
                cluster_id=cluster_id,
                name=name,
                labels=labels or {},
                status=status or "Active",
                raw_data=raw_data,
            )
            db.add(namespace)
        db.commit()
        db.refresh(namespace)
        return namespace

    @staticmethod
    def list_namespaces(
        db: Session,
        cluster_id: int,
        keyword: Optional[str] = None,
        skip: int = 0,
        limit: int = 100,
    ) -> tuple[List[K8sNamespace], int]:
        """List persisted Namespaces for cluster."""
        query = select(K8sNamespace).where(K8sNamespace.cluster_id == cluster_id)
        if keyword:
            like = f"%{keyword.strip()}%"
            query = query.where(K8sNamespace.name.ilike(like))
        total = db.execute(select(func.count()).select_from(query.subquery())).scalar_one()
        namespaces = db.scalars(query.order_by(K8sNamespace.name.asc()).offset(skip).limit(limit)).all()
        return namespaces, total

    @staticmethod
    def delete_namespace(db: Session, cluster_id: int, name: str) -> None:
        namespace = db.scalar(
            select(K8sNamespace).where(K8sNamespace.cluster_id == cluster_id, K8sNamespace.name == name)
        )
        if not namespace:
            raise AppException("命名空间不存在", status_code=404)
        if namespace.name in {"default", "kube-system"}:
            raise AppException("系统命名空间不能删除", status_code=400)
        db.delete(namespace)
        db.commit()

    @staticmethod
    def delete_cluster(db: Session, cluster_id: int) -> None:
        """Delete cluster and related resources."""
        cluster = K8sService.get_cluster(db, cluster_id)
        if not cluster:
            raise AppException("集群不存在", status_code=404)
        db.delete(cluster)
        db.commit()

    @staticmethod
    def sync_cluster_status(db: Session, cluster_id: int, status: str) -> K8sCluster:
        """Update cluster sync status and last sync time."""
        cluster = K8sService.get_cluster(db, cluster_id)
        if not cluster:
            raise AppException("集群不存在", status_code=404)

        cluster.status = status
        cluster.last_sync_at = datetime.utcnow()
        db.commit()
        db.refresh(cluster)
        return cluster

    # Deployment operations
    @staticmethod
    def create_deployment(
        db: Session,
        cluster_id: int,
        namespace: str,
        name: str,
        image: Optional[str] = None,
        replicas: Optional[int] = None,
        raw_data: Optional[dict] = None,
        ready_replicas: Optional[int] = None,
        status: Optional[str] = None,
    ) -> K8sDeployment:
        """Create or update deployment record."""
        if not K8sService.get_cluster(db, cluster_id):
            raise AppException("集群不存在", status_code=404)
        K8sService.create_namespace(db, cluster_id=cluster_id, name=namespace, status="Active")
        deployment = db.scalar(
            select(K8sDeployment).where(
                (K8sDeployment.cluster_id == cluster_id) &
                (K8sDeployment.namespace == namespace) &
                (K8sDeployment.name == name)
            )
        )

        if deployment:
            deployment.image = image or deployment.image
            deployment.replicas = replicas if replicas is not None else deployment.replicas
            deployment.ready_replicas = ready_replicas if ready_replicas is not None else deployment.ready_replicas
            deployment.status = status or deployment.status
            deployment.raw_data = raw_data or deployment.raw_data
        else:
            deployment = K8sDeployment(
                cluster_id=cluster_id,
                namespace=namespace,
                name=name,
                image=image,
                replicas=replicas,
                ready_replicas=ready_replicas,
                status=status or "Unknown",
                raw_data=raw_data,
            )
            db.add(deployment)

        db.commit()
        db.refresh(deployment)
        return deployment

    @staticmethod
    def get_deployment(db: Session, deployment_id: int) -> Optional[K8sDeployment]:
        """Get deployment by ID."""
        return db.scalar(select(K8sDeployment).where(K8sDeployment.id == deployment_id))

    @staticmethod
    def list_deployments(
        db: Session,
        cluster_id: int,
        namespace: Optional[str] = None,
        skip: int = 0,
        limit: int = 100,
    ) -> tuple[List[K8sDeployment], int]:
        """List deployments for cluster."""
        query = select(K8sDeployment).where(K8sDeployment.cluster_id == cluster_id)
        if namespace:
            query = query.where(K8sDeployment.namespace == namespace)

        total = db.execute(select(func.count()).select_from(query.subquery())).scalar_one()
        deployments = db.scalars(
            query.order_by(K8sDeployment.namespace.asc(), K8sDeployment.name.asc())
            .offset(skip)
            .limit(limit)
        ).all()
        return deployments, total

    @staticmethod
    def update_deployment(
        db: Session,
        deployment_id: int,
        **kwargs,
    ) -> K8sDeployment:
        """Update deployment."""
        deployment = K8sService.get_deployment(db, deployment_id)
        if not deployment:
            raise AppException("部署不存在", status_code=404)

        allowed_fields = {"namespace", "name", "replicas", "ready_replicas", "image", "status", "raw_data"}
        target_namespace = kwargs.get("namespace", deployment.namespace)
        target_name = kwargs.get("name", deployment.name)
        if target_namespace != deployment.namespace or target_name != deployment.name:
            existing = db.scalar(
                select(K8sDeployment).where(
                    K8sDeployment.cluster_id == deployment.cluster_id,
                    K8sDeployment.namespace == target_namespace,
                    K8sDeployment.name == target_name,
                    K8sDeployment.id != deployment.id,
                )
            )
            if existing:
                raise AppException("同一命名空间下 Deployment 已存在", status_code=409)
            K8sService.create_namespace(db, cluster_id=deployment.cluster_id, name=target_namespace, status="Active")
        for key, value in kwargs.items():
            if key in allowed_fields and value is not None:
                setattr(deployment, key, value)

        db.commit()
        db.refresh(deployment)
        return deployment

    @staticmethod
    def delete_deployment(db: Session, deployment_id: int) -> None:
        """Delete deployment record."""
        deployment = K8sService.get_deployment(db, deployment_id)
        if not deployment:
            raise AppException("部署不存在", status_code=404)
        db.delete(deployment)
        db.commit()

    # Service operations
    @staticmethod
    def create_service_resource(
        db: Session,
        cluster_id: int,
        namespace: str,
        name: str,
        service_type: Optional[str] = None,
        cluster_ip: Optional[str] = None,
        external_ip: Optional[str] = None,
        ports: Optional[list[dict]] = None,
        selector: Optional[dict] = None,
        status: Optional[str] = None,
        raw_data: Optional[dict] = None,
    ) -> K8sServiceResource:
        """Create or update a persisted Kubernetes Service record."""
        if not K8sService.get_cluster(db, cluster_id):
            raise AppException("集群不存在", status_code=404)
        service = db.scalar(
            select(K8sServiceResource).where(
                (K8sServiceResource.cluster_id == cluster_id)
                & (K8sServiceResource.namespace == namespace)
                & (K8sServiceResource.name == name)
            )
        )
        if service:
            service.service_type = service_type or service.service_type
            service.cluster_ip = cluster_ip if cluster_ip is not None else service.cluster_ip
            service.external_ip = external_ip if external_ip is not None else service.external_ip
            service.ports = ports if ports is not None else service.ports
            service.selector = selector if selector is not None else service.selector
            service.status = status or service.status
            service.raw_data = raw_data if raw_data is not None else service.raw_data
        else:
            service = K8sServiceResource(
                cluster_id=cluster_id,
                namespace=namespace,
                name=name,
                service_type=service_type,
                cluster_ip=cluster_ip,
                external_ip=external_ip,
                ports=ports,
                selector=selector,
                status=status or "Active",
                raw_data=raw_data,
            )
            db.add(service)
        db.commit()
        db.refresh(service)
        return service

    @staticmethod
    def get_service_resource(db: Session, service_id: int) -> Optional[K8sServiceResource]:
        """Get a Kubernetes Service record by ID."""
        return db.get(K8sServiceResource, service_id)

    @staticmethod
    def list_service_resources(
        db: Session,
        cluster_id: int,
        namespace: Optional[str] = None,
        skip: int = 0,
        limit: int = 100,
    ) -> tuple[List[K8sServiceResource], int]:
        """List persisted Services for a cluster."""
        query = select(K8sServiceResource).where(K8sServiceResource.cluster_id == cluster_id)
        if namespace:
            query = query.where(K8sServiceResource.namespace == namespace)
        total = db.execute(select(func.count()).select_from(query.subquery())).scalar_one()
        services = db.scalars(
            query.order_by(K8sServiceResource.namespace.asc(), K8sServiceResource.name.asc())
            .offset(skip)
            .limit(limit)
        ).all()
        return services, total

    @staticmethod
    def delete_service_resource(db: Session, service_id: int) -> None:
        """Delete a persisted Kubernetes Service record."""
        service = K8sService.get_service_resource(db, service_id)
        if not service:
            raise AppException("Service不存在", status_code=404)
        db.delete(service)
        db.commit()

    # Ingress operations
    @staticmethod
    def create_ingress_resource(
        db: Session,
        cluster_id: int,
        namespace: str,
        name: str,
        ingress_class: Optional[str] = None,
        hosts: Optional[list[str]] = None,
        paths: Optional[list[dict]] = None,
        address: Optional[str] = None,
        tls: Optional[dict] = None,
        status: Optional[str] = None,
        raw_data: Optional[dict] = None,
    ) -> K8sIngressResource:
        """Create or update a persisted Kubernetes Ingress record."""
        if not K8sService.get_cluster(db, cluster_id):
            raise AppException("集群不存在", status_code=404)
        ingress = db.scalar(
            select(K8sIngressResource).where(
                (K8sIngressResource.cluster_id == cluster_id)
                & (K8sIngressResource.namespace == namespace)
                & (K8sIngressResource.name == name)
            )
        )
        if ingress:
            ingress.ingress_class = ingress_class or ingress.ingress_class
            ingress.hosts = hosts if hosts is not None else ingress.hosts
            ingress.paths = paths if paths is not None else ingress.paths
            ingress.address = address if address is not None else ingress.address
            ingress.tls = tls if tls is not None else ingress.tls
            ingress.status = status or ingress.status
            ingress.raw_data = raw_data if raw_data is not None else ingress.raw_data
        else:
            ingress = K8sIngressResource(
                cluster_id=cluster_id,
                namespace=namespace,
                name=name,
                ingress_class=ingress_class,
                hosts=hosts,
                paths=paths,
                address=address,
                tls=tls,
                status=status or "Active",
                raw_data=raw_data,
            )
            db.add(ingress)
        db.commit()
        db.refresh(ingress)
        return ingress

    @staticmethod
    def get_ingress_resource(db: Session, ingress_id: int) -> Optional[K8sIngressResource]:
        """Get a Kubernetes Ingress record by ID."""
        return db.get(K8sIngressResource, ingress_id)

    @staticmethod
    def list_ingress_resources(
        db: Session,
        cluster_id: int,
        namespace: Optional[str] = None,
        skip: int = 0,
        limit: int = 100,
    ) -> tuple[List[K8sIngressResource], int]:
        """List persisted Ingresses for a cluster."""
        query = select(K8sIngressResource).where(K8sIngressResource.cluster_id == cluster_id)
        if namespace:
            query = query.where(K8sIngressResource.namespace == namespace)
        total = db.execute(select(func.count()).select_from(query.subquery())).scalar_one()
        ingresses = db.scalars(
            query.order_by(K8sIngressResource.namespace.asc(), K8sIngressResource.name.asc())
            .offset(skip)
            .limit(limit)
        ).all()
        return ingresses, total

    @staticmethod
    def delete_ingress_resource(db: Session, ingress_id: int) -> None:
        """Delete a persisted Kubernetes Ingress record."""
        ingress = K8sService.get_ingress_resource(db, ingress_id)
        if not ingress:
            raise AppException("Ingress不存在", status_code=404)
        db.delete(ingress)
        db.commit()

    # Helm Release operations
    @staticmethod
    def create_helm_release(
        db: Session,
        cluster_id: int,
        namespace: str,
        release_name: str,
        chart_name: Optional[str] = None,
        chart_version: Optional[str] = None,
        values: Optional[dict] = None,
        raw_data: Optional[dict] = None,
        application_id: Optional[int] = None,
        environment_id: Optional[int] = None,
        created_by: Optional[int] = None,
    ) -> HelmRelease:
        """Create or update Helm release record."""
        release = db.scalar(
            select(HelmRelease).where(
                (HelmRelease.cluster_id == cluster_id) &
                (HelmRelease.namespace == namespace) &
                (HelmRelease.release_name == release_name)
            )
        )

        if release:
            release.chart_name = chart_name or release.chart_name
            release.chart_version = chart_version or release.chart_version
            release.values = values or release.values
            release.raw_data = raw_data or release.raw_data
        else:
            release = HelmRelease(
                cluster_id=cluster_id,
                namespace=namespace,
                release_name=release_name,
                chart_name=chart_name,
                chart_version=chart_version,
                values=values,
                raw_data=raw_data,
                status="deployed",
            )
            db.add(release)

        db.commit()
        db.refresh(release)
        return release

    @staticmethod
    def get_helm_release(db: Session, release_id: int) -> Optional[HelmRelease]:
        """Get Helm release by ID."""
        return db.scalar(select(HelmRelease).where(HelmRelease.id == release_id))

    @staticmethod
    def list_helm_releases(
        db: Session,
        cluster_id: int,
        namespace: Optional[str] = None,
        skip: int = 0,
        limit: int = 100,
    ) -> tuple[List[HelmRelease], int]:
        """List Helm releases for cluster."""
        query = select(HelmRelease).where(HelmRelease.cluster_id == cluster_id)
        if namespace:
            query = query.where(HelmRelease.namespace == namespace)

        total = db.execute(select(func.count()).select_from(query.subquery())).scalar_one()
        releases = db.scalars(query.order_by(HelmRelease.updated_at.desc(), HelmRelease.id.desc()).offset(skip).limit(limit)).all()
        return releases, total

    @staticmethod
    def delete_helm_release(db: Session, release_id: int) -> None:
        """Delete Helm release record."""
        release = K8sService.get_helm_release(db, release_id)
        if not release:
            raise AppException("Helm发布不存在", status_code=404)
        db.delete(release)
        db.commit()

    # ArgoCD Application operations
    @staticmethod
    def create_argocd_app(
        db: Session,
        name: str,
        repo_url: Optional[str] = None,
        target_revision: Optional[str] = None,
        sync_policy: Optional[dict] = None,
        cluster_id: Optional[int] = None,
        raw_data: Optional[dict] = None,
    ) -> ArgoCDApplication:
        """Create or update ArgoCD application record."""
        app = db.scalar(select(ArgoCDApplication).where(ArgoCDApplication.name == name))

        if app:
            app.repo_url = repo_url or app.repo_url
            app.target_revision = target_revision or app.target_revision
            app.sync_policy = sync_policy or app.sync_policy
            app.raw_data = raw_data or app.raw_data
        else:
            app = ArgoCDApplication(
                name=name,
                repo_url=repo_url,
                target_revision=target_revision,
                sync_policy=sync_policy,
                cluster_id=cluster_id,
                raw_data=raw_data,
            )
            db.add(app)

        db.commit()
        db.refresh(app)
        return app

    @staticmethod
    def get_argocd_app(db: Session, app_id: int) -> Optional[ArgoCDApplication]:
        """Get ArgoCD application by ID."""
        return db.scalar(select(ArgoCDApplication).where(ArgoCDApplication.id == app_id))

    @staticmethod
    def list_argocd_apps(
        db: Session,
        cluster_id: Optional[int] = None,
        skip: int = 0,
        limit: int = 100,
    ) -> tuple[List[ArgoCDApplication], int]:
        """List ArgoCD applications."""
        query = select(ArgoCDApplication)
        if cluster_id:
            query = query.where(ArgoCDApplication.cluster_id == cluster_id)

        total = db.execute(select(func.count()).select_from(query.subquery())).scalar_one()
        apps = db.scalars(query.order_by(ArgoCDApplication.updated_at.desc(), ArgoCDApplication.id.desc()).offset(skip).limit(limit)).all()
        return apps, total

    @staticmethod
    def delete_argocd_app(db: Session, app_id: int) -> None:
        """Delete ArgoCD application record."""
        app = K8sService.get_argocd_app(db, app_id)
        if not app:
            raise AppException("ArgoCD应用不存在", status_code=404)
        db.delete(app)
        db.commit()
