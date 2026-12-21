"""GitHub Actions Provider implementation."""
import asyncio
from typing import Optional, List, Dict, Any
from urllib.parse import urlparse
import httpx

from app.providers.ci.base import PipelineProvider, Project, Pipeline, Build
from app.core.exceptions import AppException


class GitHubActionsProvider(PipelineProvider):
    """GitHub Actions CI platform provider."""

    def __init__(self, name: str, base_url: str, api_token: str, **kwargs):
        super().__init__(name=name, base_url=base_url, api_token=api_token, **kwargs)
        host = urlparse(self.base_url).netloc.lower()
        if host in {"github.com", "www.github.com"}:
            self.api_base_url = "https://api.github.com"
        else:
            self.api_base_url = self.base_url.rstrip("/")

    def _request_base_url(self) -> str:
        # github.com UI URLs are intentionally mapped to api.github.com.
        return self.api_base_url

    async def test_connection(self) -> bool:
        """Test connection to GitHub."""
        try:
            async with self._client(timeout=10) as client:
                response = await client.get(
                    f"{self.api_base_url}/user",
                    headers={
                        "Authorization": f"token {self.api_token}",
                        "Accept": "application/vnd.github.v3+json",
                    },
                )
                return response.status_code == 200
        except Exception as e:
            raise AppException(400, f"GitHub 连接失败: {str(e)}")

    async def get_projects(self) -> List[Project]:
        """Get list of GitHub repositories."""
        try:
            async with self._client(timeout=30) as client:
                response = await client.get(
                    f"{self.api_base_url}/user/repos?per_page=100",
                    headers={
                        "Authorization": f"token {self.api_token}",
                        "Accept": "application/vnd.github.v3+json",
                    },
                )
                response.raise_for_status()
                repos = response.json()

                projects = []
                for repo in repos:
                    projects.append(
                        Project(
                            id=str(repo["id"]),
                            name=repo["full_name"],
                            key=f"{repo['owner']['login']}/{repo['name']}",
                            url=repo["html_url"],
                        )
                    )
                return projects
        except Exception as e:
            raise AppException(400, f"获取 GitHub 项目失败: {str(e)}")

    async def get_pipelines(self, project_key: str) -> List[Pipeline]:
        """Get GitHub Actions workflows for a repository."""
        try:
            owner, repo = project_key.split("/")
            async with self._client(timeout=30) as client:
                response = await client.get(
                    f"{self.api_base_url}/repos/{owner}/{repo}/actions/workflows",
                    headers={
                        "Authorization": f"token {self.api_token}",
                        "Accept": "application/vnd.github.v3+json",
                    },
                )
                response.raise_for_status()
                data = response.json()

                pipelines = []
                for workflow in data.get("workflows", []):
                    pipelines.append(
                        Pipeline(
                            id=str(workflow["id"]),
                            name=workflow["name"],
                            key=workflow["path"],
                            status="active" if workflow["state"] == "active" else "disabled",
                            url=workflow["html_url"],
                        )
                    )
                return pipelines
        except Exception as e:
            raise AppException(400, f"获取 GitHub Actions 流水线失败: {str(e)}")

    async def trigger_pipeline(
        self,
        project_key: str,
        pipeline_key: str,
        branch: Optional[str] = None,
        parameters: Optional[Dict[str, Any]] = None,
    ) -> str:
        """Trigger a GitHub Actions workflow."""
        try:
            owner, repo = project_key.split("/")
            if not branch:
                branch = "main"

            payload = {"ref": branch}
            if parameters:
                payload["inputs"] = parameters

            async with self._client(timeout=30) as client:
                response = await client.post(
                    f"{self.api_base_url}/repos/{owner}/{repo}/actions/workflows/{pipeline_key}/dispatches",
                    headers={
                        "Authorization": f"token {self.api_token}",
                        "Accept": "application/vnd.github.v3+json",
                    },
                    json=payload,
                )
                response.raise_for_status()

                # GitHub doesn't return run ID immediately, fetch the latest run.
                await asyncio.sleep(1)

                runs_response = await client.get(
                    f"{self.api_base_url}/repos/{owner}/{repo}/actions/runs?per_page=1",
                    headers={
                        "Authorization": f"token {self.api_token}",
                        "Accept": "application/vnd.github.v3+json",
                    },
                )
                runs = runs_response.json()
                if runs.get("workflow_runs"):
                    return str(runs["workflow_runs"][0]["id"])
                return "unknown"
        except Exception as e:
            raise AppException(400, f"触发 GitHub Actions 工作流失败: {str(e)}")

    async def get_build_status(
        self,
        project_key: str,
        pipeline_key: str,
        build_number: str,
    ) -> Build:
        """Get status of a GitHub Actions workflow run."""
        try:
            owner, repo = project_key.split("/")
            async with self._client(timeout=30) as client:
                response = await client.get(
                    f"{self.api_base_url}/repos/{owner}/{repo}/actions/runs/{build_number}",
                    headers={
                        "Authorization": f"token {self.api_token}",
                        "Accept": "application/vnd.github.v3+json",
                    },
                )
                response.raise_for_status()
                run = response.json()

                # Map GitHub status to standard status
                status_map = {
                    "completed": "success" if run.get("conclusion") == "success" else "failure",
                    "in_progress": "running",
                    "queued": "running",
                    "requested": "running",
                    "waiting": "running",
                }
                status = status_map.get(run.get("status"), "unknown")
                if status == "failure" and run.get("conclusion") == "cancelled":
                    status = "cancelled"

                return Build(
                    number=build_number,
                    status=status,
                    branch=run.get("head_branch"),
                    commit_sha=run.get("head_sha"),
                    commit_message=None,
                    triggered_by=run.get("actor", {}).get("login"),
                    started_at=run.get("created_at"),
                    completed_at=run.get("updated_at"),
                    duration_seconds=None,
                    url=run.get("html_url", ""),
                )
        except Exception as e:
            raise AppException(400, f"获取 GitHub Actions 运行状态失败: {str(e)}")

    async def get_logs(
        self,
        project_key: str,
        pipeline_key: str,
        build_number: str,
    ) -> str:
        """Get logs from GitHub Actions workflow run."""
        try:
            owner, repo = project_key.split("/")
            async with self._client(timeout=60) as client:
                response = await client.get(
                    f"{self.api_base_url}/repos/{owner}/{repo}/actions/runs/{build_number}/attempts/1/logs",
                    headers={
                        "Authorization": f"token {self.api_token}",
                        "Accept": "application/vnd.github.v3+json",
                    },
                    follow_redirects=True,
                )
                response.raise_for_status()
                return response.text
        except Exception as e:
            raise AppException(400, f"获取 GitHub Actions 日志失败: {str(e)}")

    async def cancel_build(
        self,
        project_key: str,
        pipeline_key: str,
        build_number: str,
    ) -> bool:
        """Cancel a GitHub Actions workflow run."""
        try:
            owner, repo = project_key.split("/")
            async with self._client(timeout=30) as client:
                response = await client.post(
                    f"{self.api_base_url}/repos/{owner}/{repo}/actions/runs/{build_number}/cancel",
                    headers={
                        "Authorization": f"token {self.api_token}",
                        "Accept": "application/vnd.github.v3+json",
                    },
                )
                return response.status_code in (202, 204)
        except Exception as e:
            raise AppException(400, f"取消 GitHub Actions 工作流失败: {str(e)}")
