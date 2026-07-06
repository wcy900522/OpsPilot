"""Jenkins CI Provider implementation."""
import asyncio
from typing import Optional, List, Dict, Any
import httpx
from datetime import datetime
import re
from urllib.parse import urlencode

from app.providers.ci.base import PipelineProvider, Project, Pipeline, Build
from app.core.exceptions import AppException


class JenkinsProvider(PipelineProvider):
    """Jenkins CI platform provider."""

    async def test_connection(self) -> bool:
        """Test connection to Jenkins."""
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                response = await client.get(
                    f"{self.base_url}/api/json",
                    auth=(self.api_token, ""),
                    headers={"Accept": "application/json"},
                )
                return response.status_code == 200
        except Exception as e:
            raise AppException(400, f"Jenkins 连接失败: {str(e)}")

    async def get_projects(self) -> List[Project]:
        """Get list of Jenkins jobs as projects."""
        try:
            async with httpx.AsyncClient(timeout=30) as client:
                response = await client.get(
                    f"{self.base_url}/api/json?tree=jobs[name,fullName,url]",
                    auth=(self.api_token, ""),
                    headers={"Accept": "application/json"},
                )
                response.raise_for_status()
                data = response.json()

                projects = []
                for job in data.get("jobs", []):
                    projects.append(
                        Project(
                            id=job["name"],
                            name=job["fullName"],
                            key=job["name"],
                            url=job["url"],
                        )
                    )
                return projects
        except Exception as e:
            raise AppException(400, f"获取 Jenkins 项目失败: {str(e)}")

    async def get_pipelines(self, project_key: str) -> List[Pipeline]:
        """Get pipelines for a Jenkins job."""
        # In Jenkins, jobs are essentially pipelines
        # Get job details
        try:
            async with httpx.AsyncClient(timeout=30) as client:
                response = await client.get(
                    f"{self.base_url}/job/{project_key}/api/json?tree=name,color,url",
                    auth=(self.api_token, ""),
                    headers={"Accept": "application/json"},
                )
                response.raise_for_status()
                job = response.json()

                status = "active" if "disabled" not in job.get("color", "") else "disabled"

                return [
                    Pipeline(
                        id=job["name"],
                        name=job["name"],
                        key=job["name"],
                        status=status,
                        url=job["url"],
                    )
                ]
        except Exception as e:
            raise AppException(400, f"获取 Jenkins 流水线失败: {str(e)}")

    async def trigger_pipeline(
        self,
        project_key: str,
        pipeline_key: str,
        branch: Optional[str] = None,
        parameters: Optional[Dict[str, Any]] = None,
    ) -> str:
        """Trigger a Jenkins job."""
        try:
            # Build trigger URL
            if parameters:
                param_str = urlencode(parameters)
                trigger_url = (
                    f"{self.base_url}/job/{project_key}/buildWithParameters?{param_str}"
                )
            else:
                trigger_url = f"{self.base_url}/job/{project_key}/build"

            async with httpx.AsyncClient(timeout=30) as client:
                response = await client.post(
                    trigger_url,
                    auth=(self.api_token, ""),
                )
                response.raise_for_status()

                # Get the next build number
                await asyncio.sleep(1)  # Wait for job to start
                job_response = await client.get(
                    f"{self.base_url}/job/{project_key}/api/json?tree=nextBuildNumber",
                    auth=(self.api_token, ""),
                )
                job_data = job_response.json()
                build_number = str(job_data["nextBuildNumber"] - 1)

                return build_number
        except Exception as e:
            raise AppException(400, f"触发 Jenkins 构建失败: {str(e)}")

    async def get_build_status(
        self,
        project_key: str,
        pipeline_key: str,
        build_number: str,
    ) -> Build:
        """Get status of a Jenkins build."""
        try:
            async with httpx.AsyncClient(timeout=30) as client:
                response = await client.get(
                    f"{self.base_url}/job/{project_key}/{build_number}/api/json?tree=result,timestamp,duration,building,changeSet[items[commitMessage]]",
                    auth=(self.api_token, ""),
                    headers={"Accept": "application/json"},
                )
                response.raise_for_status()
                build = response.json()

                # Map Jenkins status to standard status
                if build.get("building"):
                    status = "running"
                elif build.get("result") == "SUCCESS":
                    status = "success"
                elif build.get("result") == "FAILURE":
                    status = "failure"
                else:
                    status = "cancelled"

                timestamp_ms = build.get("timestamp", 0)
                started_at = (
                    datetime.fromtimestamp(timestamp_ms / 1000).isoformat()
                    if timestamp_ms
                    else None
                )

                duration_seconds = None
                if not build.get("building") and build.get("duration"):
                    duration_seconds = build["duration"] // 1000

                return Build(
                    number=build_number,
                    status=status,
                    branch=None,  # Jenkins doesn't provide branch in API
                    commit_sha=None,
                    commit_message=None,
                    triggered_by=None,
                    started_at=started_at,
                    completed_at=None,
                    duration_seconds=duration_seconds,
                    url=f"{self.base_url}/job/{project_key}/{build_number}/",
                )
        except Exception as e:
            raise AppException(400, f"获取 Jenkins 构建状态失败: {str(e)}")

    async def get_logs(
        self,
        project_key: str,
        pipeline_key: str,
        build_number: str,
    ) -> str:
        """Get build logs from Jenkins."""
        try:
            async with httpx.AsyncClient(timeout=60) as client:
                response = await client.get(
                    f"{self.base_url}/job/{project_key}/{build_number}/consoleText",
                    auth=(self.api_token, ""),
                )
                response.raise_for_status()
                return response.text
        except Exception as e:
            raise AppException(400, f"获取 Jenkins 日志失败: {str(e)}")

    async def cancel_build(
        self,
        project_key: str,
        pipeline_key: str,
        build_number: str,
    ) -> bool:
        """Cancel a Jenkins build."""
        try:
            async with httpx.AsyncClient(timeout=30) as client:
                response = await client.post(
                    f"{self.base_url}/job/{project_key}/{build_number}/stop",
                    auth=(self.api_token, ""),
                )
                return response.status_code in (200, 204, 302)
        except Exception as e:
            raise AppException(400, f"取消 Jenkins 构建失败: {str(e)}")
