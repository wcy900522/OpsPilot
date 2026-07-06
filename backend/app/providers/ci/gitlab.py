"""GitLab CI Provider implementation."""
from typing import Optional, List, Dict, Any
import httpx

from app.providers.ci.base import PipelineProvider, Project, Pipeline, Build
from app.core.exceptions import AppException


class GitLabProvider(PipelineProvider):
    """GitLab CI platform provider."""

    async def test_connection(self) -> bool:
        """Test connection to GitLab."""
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                response = await client.get(
                    f"{self.base_url}/api/v4/user",
                    headers={"PRIVATE-TOKEN": self.api_token},
                )
                return response.status_code == 200
        except Exception as e:
            raise AppException(400, f"GitLab 连接失败: {str(e)}")

    async def get_projects(self) -> List[Project]:
        """Get list of GitLab projects."""
        try:
            async with httpx.AsyncClient(timeout=30) as client:
                response = await client.get(
                    f"{self.base_url}/api/v4/projects?per_page=100",
                    headers={"PRIVATE-TOKEN": self.api_token},
                )
                response.raise_for_status()
                data = response.json()

                projects = []
                for project in data:
                    projects.append(
                        Project(
                            id=str(project["id"]),
                            name=project["name"],
                            key=f"{project['id']}",
                            url=project["web_url"],
                        )
                    )
                return projects
        except Exception as e:
            raise AppException(400, f"获取 GitLab 项目失败: {str(e)}")

    async def get_pipelines(self, project_key: str) -> List[Pipeline]:
        """Get CI/CD pipelines for a GitLab project."""
        try:
            async with httpx.AsyncClient(timeout=30) as client:
                # Get project info
                response = await client.get(
                    f"{self.base_url}/api/v4/projects/{project_key}",
                    headers={"PRIVATE-TOKEN": self.api_token},
                )
                response.raise_for_status()
                project = response.json()

                # In GitLab, we treat the project itself as a pipeline
                return [
                    Pipeline(
                        id=str(project["id"]),
                        name=project["name"],
                        key=project_key,
                        status="active",
                        url=project["web_url"],
                    )
                ]
        except Exception as e:
            raise AppException(400, f"获取 GitLab 流水线失败: {str(e)}")

    async def trigger_pipeline(
        self,
        project_key: str,
        pipeline_key: str,
        branch: Optional[str] = None,
        parameters: Optional[Dict[str, Any]] = None,
    ) -> str:
        """Trigger a GitLab pipeline."""
        try:
            if not branch:
                branch = "main"

            payload = {"ref": branch}
            if parameters:
                payload["variables"] = [
                    {"key": str(key), "value": str(value)}
                    for key, value in parameters.items()
                ]

            async with httpx.AsyncClient(timeout=30) as client:
                response = await client.post(
                    f"{self.base_url}/api/v4/projects/{project_key}/pipeline",
                    headers={"PRIVATE-TOKEN": self.api_token},
                    json=payload,
                )
                response.raise_for_status()
                pipeline = response.json()
                return str(pipeline["id"])
        except Exception as e:
            raise AppException(400, f"触发 GitLab 流水线失败: {str(e)}")

    async def get_build_status(
        self,
        project_key: str,
        pipeline_key: str,
        build_number: str,
    ) -> Build:
        """Get status of a GitLab pipeline."""
        try:
            async with httpx.AsyncClient(timeout=30) as client:
                response = await client.get(
                    f"{self.base_url}/api/v4/projects/{project_key}/pipelines/{build_number}",
                    headers={"PRIVATE-TOKEN": self.api_token},
                )
                response.raise_for_status()
                pipeline = response.json()

                # Map GitLab status to standard status
                status_map = {
                    "success": "success",
                    "failed": "failure",
                    "running": "running",
                    "pending": "running",
                    "canceled": "cancelled",
                }
                status = status_map.get(pipeline.get("status", "unknown"), "unknown")

                return Build(
                    number=build_number,
                    status=status,
                    branch=pipeline.get("ref"),
                    commit_sha=pipeline.get("sha"),
                    commit_message=None,
                    triggered_by=pipeline.get("user", {}).get("username"),
                    started_at=pipeline.get("created_at"),
                    completed_at=pipeline.get("finished_at"),
                    duration_seconds=pipeline.get("duration"),
                    url=pipeline.get("web_url", ""),
                )
        except Exception as e:
            raise AppException(400, f"获取 GitLab 流水线状态失败: {str(e)}")

    async def get_logs(
        self,
        project_key: str,
        pipeline_key: str,
        build_number: str,
    ) -> str:
        """Get pipeline logs from GitLab."""
        try:
            async with httpx.AsyncClient(timeout=60) as client:
                # Get jobs for the pipeline
                response = await client.get(
                    f"{self.base_url}/api/v4/projects/{project_key}/pipelines/{build_number}/jobs",
                    headers={"PRIVATE-TOKEN": self.api_token},
                )
                response.raise_for_status()
                jobs = response.json()

                if not jobs:
                    return "No jobs found in pipeline"

                # Get logs from the first job
                job_id = jobs[0]["id"]
                logs_response = await client.get(
                    f"{self.base_url}/api/v4/projects/{project_key}/jobs/{job_id}/trace",
                    headers={"PRIVATE-TOKEN": self.api_token},
                )
                logs_response.raise_for_status()
                return logs_response.text
        except Exception as e:
            raise AppException(400, f"获取 GitLab 日志失败: {str(e)}")

    async def cancel_build(
        self,
        project_key: str,
        pipeline_key: str,
        build_number: str,
    ) -> bool:
        """Cancel a GitLab pipeline."""
        try:
            async with httpx.AsyncClient(timeout=30) as client:
                response = await client.post(
                    f"{self.base_url}/api/v4/projects/{project_key}/pipelines/{build_number}/cancel",
                    headers={"PRIVATE-TOKEN": self.api_token},
                )
                return response.status_code in (200, 201)
        except Exception as e:
            raise AppException(400, f"取消 GitLab 流水线失败: {str(e)}")
