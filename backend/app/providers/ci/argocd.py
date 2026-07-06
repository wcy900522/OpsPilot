"""ArgoCD provider implementation for delivery pipelines."""
from datetime import datetime
from typing import Any, Dict, List, Optional

import httpx

from app.core.exceptions import AppException
from app.providers.ci.base import Build, Pipeline, PipelineProvider, Project


class ArgoCDProvider(PipelineProvider):
    """Treat ArgoCD applications as deployable pipelines."""

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_token}",
            "Accept": "application/json",
        }

    async def test_connection(self) -> bool:
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                response = await client.get(
                    f"{self.base_url}/api/v1/applications",
                    headers=self._headers(),
                )
                return response.status_code == 200
        except Exception as exc:  # noqa: BLE001
            raise AppException(f"ArgoCD 连接失败: {exc}", status_code=400) from exc

    async def get_projects(self) -> List[Project]:
        try:
            async with httpx.AsyncClient(timeout=30) as client:
                response = await client.get(
                    f"{self.base_url}/api/v1/applications",
                    headers=self._headers(),
                )
                response.raise_for_status()
                payload = response.json()
            projects = []
            for app in payload.get("items", []):
                metadata = app.get("metadata") or {}
                spec = app.get("spec") or {}
                source = spec.get("source") or {}
                name = metadata.get("name")
                if not name:
                    continue
                projects.append(
                    Project(
                        id=name,
                        name=name,
                        key=name,
                        url=source.get("repoURL") or f"{self.base_url}/applications/{name}",
                    )
                )
            return projects
        except Exception as exc:  # noqa: BLE001
            raise AppException(f"获取 ArgoCD 应用失败: {exc}", status_code=400) from exc

    async def get_pipelines(self, project_key: str) -> List[Pipeline]:
        try:
            app = await self._get_application(project_key)
            status = (app.get("status") or {}).get("sync", {}).get("status", "Unknown")
            return [
                Pipeline(
                    id=project_key,
                    name=project_key,
                    key=project_key,
                    status="active" if status != "Unknown" else "unknown",
                    url=f"{self.base_url}/applications/{project_key}",
                )
            ]
        except Exception as exc:  # noqa: BLE001
            raise AppException(f"获取 ArgoCD 流水线失败: {exc}", status_code=400) from exc

    async def trigger_pipeline(
        self,
        project_key: str,
        pipeline_key: str,
        branch: Optional[str] = None,
        parameters: Optional[Dict[str, Any]] = None,
    ) -> str:
        try:
            payload: dict[str, Any] = {"prune": False, "dryRun": False}
            revision = branch or (parameters or {}).get("revision")
            if revision:
                payload["revision"] = revision
            if parameters:
                payload.update({key: value for key, value in parameters.items() if key not in {"revision"}})
            app_name = project_key or pipeline_key
            async with httpx.AsyncClient(timeout=30) as client:
                response = await client.post(
                    f"{self.base_url}/api/v1/applications/{app_name}/sync",
                    headers=self._headers(),
                    json=payload,
                )
                response.raise_for_status()
            return f"sync-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}"
        except Exception as exc:  # noqa: BLE001
            raise AppException(f"触发 ArgoCD 同步失败: {exc}", status_code=400) from exc

    async def get_build_status(
        self,
        project_key: str,
        pipeline_key: str,
        build_number: str,
    ) -> Build:
        try:
            app_name = project_key or pipeline_key
            app = await self._get_application(app_name)
            status_payload = app.get("status") or {}
            operation = status_payload.get("operationState") or {}
            phase = (operation.get("phase") or "").lower()
            health = (status_payload.get("health") or {}).get("status")
            sync = (status_payload.get("sync") or {}).get("status")
            if phase in {"running", "terminating"}:
                status = "running"
            elif phase == "succeeded" or (health == "Healthy" and sync == "Synced"):
                status = "success"
            elif phase in {"failed", "error"} or health == "Degraded":
                status = "failure"
            else:
                status = "unknown"
            started_at = operation.get("startedAt")
            completed_at = operation.get("finishedAt")
            return Build(
                number=build_number,
                status=status,
                branch=(status_payload.get("sync") or {}).get("revision"),
                commit_sha=(status_payload.get("sync") or {}).get("revision"),
                commit_message=None,
                triggered_by=None,
                started_at=started_at,
                completed_at=completed_at,
                duration_seconds=None,
                url=f"{self.base_url}/applications/{app_name}",
            )
        except Exception as exc:  # noqa: BLE001
            raise AppException(f"获取 ArgoCD 同步状态失败: {exc}", status_code=400) from exc

    async def get_logs(
        self,
        project_key: str,
        pipeline_key: str,
        build_number: str,
    ) -> str:
        app_name = project_key or pipeline_key
        app = await self._get_application(app_name)
        operation = ((app.get("status") or {}).get("operationState") or {})
        message = operation.get("message") or "ArgoCD application has no operation message."
        return message

    async def cancel_build(
        self,
        project_key: str,
        pipeline_key: str,
        build_number: str,
    ) -> bool:
        app_name = project_key or pipeline_key
        try:
            async with httpx.AsyncClient(timeout=30) as client:
                response = await client.delete(
                    f"{self.base_url}/api/v1/applications/{app_name}/operation",
                    headers=self._headers(),
                )
            return response.status_code in {200, 204}
        except Exception as exc:  # noqa: BLE001
            raise AppException(f"取消 ArgoCD 同步失败: {exc}", status_code=400) from exc

    async def _get_application(self, app_name: str) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.get(
                f"{self.base_url}/api/v1/applications/{app_name}",
                headers=self._headers(),
            )
            response.raise_for_status()
            return response.json()
