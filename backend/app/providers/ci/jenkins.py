"""Jenkins CI Provider implementation."""
import asyncio
from typing import Optional, List, Dict, Any
import httpx
from datetime import datetime
from urllib.parse import quote, urlencode, urlparse

from app.providers.ci.base import PipelineProvider, Project, Pipeline, Build
from app.core.exceptions import AppException


class JenkinsProvider(PipelineProvider):
    """Jenkins CI platform provider."""

    def _auth(self) -> tuple[str, str]:
        if ":" in self.api_token:
            username, token = self.api_token.split(":", 1)
            return username, token
        return self.api_token, ""

    def _job_url(self, job_name: str, suffix: str = "") -> str:
        segments = [quote(part, safe="") for part in job_name.strip("/").split("/") if part]
        job_path = "/job/".join(segments)
        if suffix and not suffix.startswith("/"):
            suffix = f"/{suffix}"
        return f"{self.base_url}/job/{job_path}{suffix}"

    def _map_http_error(self, exc: Exception, action: str) -> AppException:
        host = urlparse(self.base_url).hostname or self.base_url
        if isinstance(exc, httpx.TimeoutException):
            return AppException(
                f"{action}超时：Jenkins 地址 {self.base_url} 在限定时间内无响应",
                status_code=504,
                code="ci_provider_timeout",
                details={"host": host, "base_url": self.base_url},
            )
        if isinstance(exc, httpx.ConnectError):
            raw = str(exc)
            if "Name or service not known" in raw or "Temporary failure in name resolution" in raw:
                return AppException(
                    f"{action}失败：Jenkins 主机名 {host} 无法解析。当前后端运行在宿主机时不能使用仅 Docker 内部可见的主机名，请把 CI 平台地址改为后端可访问的 Jenkins URL。",
                    status_code=502,
                    code="ci_provider_dns_error",
                    details={"host": host, "base_url": self.base_url},
                )
            return AppException(
                f"{action}失败：无法连接 Jenkins {self.base_url}，请检查端口、防火墙和服务状态",
                status_code=502,
                code="ci_provider_connect_error",
                details={"host": host, "base_url": self.base_url, "error": raw},
            )
        if isinstance(exc, httpx.HTTPStatusError):
            status_code = exc.response.status_code
            if status_code in {401, 403}:
                message = f"{action}失败：Jenkins 认证失败或无权限，状态码 {status_code}"
            elif status_code == 404:
                message = f"{action}失败：Jenkins Job 或构建号不存在，状态码 404"
            else:
                message = f"{action}失败：Jenkins 返回 HTTP {status_code}"
            return AppException(
                message,
                status_code=502 if status_code >= 500 else 400,
                code="ci_provider_http_error",
                details={"host": host, "base_url": self.base_url, "status_code": status_code},
            )
        return AppException(
            f"{action}失败：{str(exc)}",
            status_code=502,
            code="ci_provider_error",
            details={"host": host, "base_url": self.base_url},
        )

    async def _request(self, method: str, url: str, action: str, **kwargs) -> httpx.Response:
        try:
            async with httpx.AsyncClient(timeout=kwargs.pop("timeout", 30)) as client:
                response = await client.request(
                    method,
                    url,
                    auth=self._auth(),
                    headers=kwargs.pop("headers", None),
                    **kwargs,
                )
                response.raise_for_status()
                return response
        except Exception as exc:
            raise self._map_http_error(exc, action) from exc

    async def test_connection(self) -> bool:
        """Test connection to Jenkins."""
        await self._request(
            "GET",
            f"{self.base_url}/api/json",
            "Jenkins 连接测试",
            timeout=10,
            headers={"Accept": "application/json"},
        )
        return True

    async def get_projects(self) -> List[Project]:
        """Get list of Jenkins jobs as projects."""
        response = await self._request(
            "GET",
            f"{self.base_url}/api/json?tree=jobs[name,fullName,url]",
            "获取 Jenkins 项目",
            headers={"Accept": "application/json"},
        )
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

    async def get_pipelines(self, project_key: str) -> List[Pipeline]:
        """Get pipelines for a Jenkins job."""
        # In Jenkins, jobs are essentially pipelines
        # Get job details
        response = await self._request(
            "GET",
            self._job_url(project_key, "api/json?tree=name,color,url"),
            "获取 Jenkins 流水线",
            headers={"Accept": "application/json"},
        )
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
                trigger_url = self._job_url(project_key, f"buildWithParameters?{param_str}")
            else:
                trigger_url = self._job_url(project_key, "build")

            await self._request("POST", trigger_url, "触发 Jenkins 构建")

            # Get the next build number
            await asyncio.sleep(1)  # Wait for job to start
            job_response = await self._request(
                "GET",
                self._job_url(project_key, "api/json?tree=nextBuildNumber"),
                "获取 Jenkins 构建号",
                headers={"Accept": "application/json"},
            )
            job_data = job_response.json()
            build_number = str(job_data["nextBuildNumber"] - 1)

            return build_number
        except Exception as e:
            if isinstance(e, AppException):
                raise
            raise AppException("触发 Jenkins 构建失败", status_code=502, details=str(e)) from e

    async def get_build_status(
        self,
        project_key: str,
        pipeline_key: str,
        build_number: str,
    ) -> Build:
        """Get status of a Jenkins build."""
        response = await self._request(
            "GET",
            self._job_url(project_key, f"{quote(build_number, safe='')}/api/json?tree=result,timestamp,duration,building,changeSet[items[commitMessage]]"),
            "获取 Jenkins 构建状态",
            headers={"Accept": "application/json"},
        )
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
            url=self._job_url(project_key, f"{quote(build_number, safe='')}/"),
        )

    async def get_logs(
        self,
        project_key: str,
        pipeline_key: str,
        build_number: str,
    ) -> str:
        """Get build logs from Jenkins."""
        response = await self._request(
            "GET",
            self._job_url(project_key, f"{quote(build_number, safe='')}/consoleText"),
            "获取 Jenkins 日志",
            timeout=60,
        )
        return response.text

    async def cancel_build(
        self,
        project_key: str,
        pipeline_key: str,
        build_number: str,
    ) -> bool:
        """Cancel a Jenkins build."""
        await self._request(
            "POST",
            self._job_url(project_key, f"{quote(build_number, safe='')}/stop"),
            "取消 Jenkins 构建",
        )
        return True
