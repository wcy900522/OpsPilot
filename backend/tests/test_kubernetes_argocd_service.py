"""Tests for real Argo CD REST integration and operation audit."""
from __future__ import annotations

import asyncio
import json

import httpx
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.core.crypto import encrypt
from app.database.base import Base
from app.models.kubernetes_argocd import KubernetesArgoCDOperation, KubernetesArgoCDServer
from app.models.user import User
from app.services.kubernetes_argocd_service import ArgoCDGateway, KubernetesArgoCDService


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    yield session
    session.close()


def server() -> KubernetesArgoCDServer:
    return KubernetesArgoCDServer(
        id=3,
        name="delivery",
        base_url="https://argocd.example.test",
        token=encrypt("argocd-token"),
        verify_tls=False,
        status="active",
    )


def test_argocd_gateway_lists_and_redacts_sensitive_fields():
    async def run():
        def handler(request: httpx.Request) -> httpx.Response:
            if request.url.path == "/api/v1/applications":
                return httpx.Response(200, json={"items": [{
                    "metadata": {"name": "api", "namespace": "argocd"},
                    "spec": {
                        "project": "platform",
                        "source": {"repoURL": "https://git.example/api", "targetRevision": "main"},
                        "destination": {"server": "https://kubernetes.default.svc", "namespace": "prod"},
                    },
                    "status": {"health": {"status": "Healthy"}, "sync": {"status": "Synced", "revision": "abc"}},
                }]})
            if request.url.path == "/api/v1/applications/api":
                return httpx.Response(200, json={
                    "metadata": {"name": "api", "managedFields": [{"manager": "argocd"}]},
                    "spec": {"source": {"repoURL": "https://git.example/api", "helm": {
                        "values": "password: secret", "parameters": [{"name": "password", "value": "secret"}],
                    }}},
                    "status": {"history": [{"id": 4, "revision": "abc"}], "resources": []},
                })
            if request.url.path == "/api/v1/repositories":
                return httpx.Response(200, json={"items": [{"repo": "https://git.example/api", "password": "secret"}]})
            return httpx.Response(404, json={"message": "not found"})

        gateway = ArgoCDGateway(server())
        await gateway.client.aclose()
        gateway.client = httpx.AsyncClient(
            transport=httpx.MockTransport(handler),
            base_url="https://argocd.example.test",
            headers={"Authorization": "Bearer argocd-token"},
        )
        try:
            applications = await gateway.applications(project="platform")
            detail = await gateway.application("api")
            repositories = await gateway.repositories()
        finally:
            await gateway.client.aclose()

        assert applications[0]["health_status"] == "Healthy"
        assert applications[0]["destination_namespace"] == "prod"
        assert detail["history"][0]["id"] == 4
        serialized = json.dumps(detail)
        assert "password: secret" not in serialized
        assert '"value": "secret"' not in serialized
        assert "managedFields" not in detail["application"]["metadata"]
        assert repositories[0]["password"] == "<redacted>"

    asyncio.run(run())


def test_argocd_sync_uses_real_api_contract_and_dry_run():
    async def run():
        captured = {}

        def handler(request: httpx.Request) -> httpx.Response:
            captured["path"] = request.url.path
            captured["body"] = json.loads(request.content)
            return httpx.Response(200, json={
                "metadata": {"name": "api"},
                "spec": {"project": "default"},
                "status": {"sync": {"status": "OutOfSync"}},
            })

        gateway = ArgoCDGateway(server())
        await gateway.client.aclose()
        gateway.client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        try:
            result = await gateway.sync("api", revision="v2", prune=True, dry_run=True, strategy="hook")
        finally:
            await gateway.client.aclose()

        assert captured["path"] == "/api/v1/applications/api/sync"
        assert captured["body"] == {
            "prune": True, "dryRun": True, "revision": "v2", "strategy": {"hook": {}},
        }
        assert result["dry_run"] is True

    asyncio.run(run())


def test_argocd_operation_is_audited_without_token(db):
    user = User(username="release-admin", password_hash="x", role="admin")
    target = server()
    target.id = None
    db.add_all([user, target])
    db.commit()

    async def operation():
        return {"summary": {"name": "api", "sync_status": "Synced"}, "dry_run": True}

    record, _ = asyncio.run(KubernetesArgoCDService.execute(
        db,
        target,
        application="api",
        action="sync",
        user=user,
        client_ip="127.0.0.1",
        request_summary={"revision": "v2", "dry_run": True},
        operation=operation,
        dry_run=True,
    ))

    persisted = db.scalar(select(KubernetesArgoCDOperation))
    assert record.status == "validated"
    assert persisted.result_summary["sync_status"] == "Synced"
    assert "argocd-token" not in str(persisted.request_summary)
    assert persisted.duration_ms is not None


def test_argocd_running_operation_constraint_blocks_multi_worker_race(db):
    user = User(username="concurrency-admin", password_hash="x", role="admin")
    target = server()
    target.id = None
    db.add_all([user, target])
    db.commit()
    db.add(KubernetesArgoCDOperation(
        operation_id="already-running",
        server_id=target.id,
        application="api",
        action="sync",
        status="running",
        username=user.username,
        started_at=__import__("datetime").datetime.now(__import__("datetime").timezone.utc),
    ))
    db.commit()

    async def operation():
        return {"summary": {"name": "api"}}

    from app.core.exceptions import AppException
    with pytest.raises(AppException) as raised:
        asyncio.run(KubernetesArgoCDService.execute(
            db, target, application="api", action="refresh", user=user,
            client_ip=None, request_summary={}, operation=operation,
        ))
    assert raised.value.status_code == 409
