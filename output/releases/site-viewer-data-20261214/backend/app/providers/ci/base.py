"""CI Provider base class - unified interface for all CI platforms."""
from abc import ABC, abstractmethod
from typing import Optional, List, Dict, Any
from dataclasses import dataclass

import httpx

from app.services.notification_sender import external_async_http_client


@dataclass
class Project:
    """CI Project representation."""
    id: str
    name: str
    key: str
    url: str


@dataclass
class Pipeline:
    """CI Pipeline/Job representation."""
    id: str
    name: str
    key: str
    status: str  # active, disabled
    url: str


@dataclass
class Build:
    """Build/Job run representation."""
    number: str
    status: str  # success, failure, running, cancelled
    branch: Optional[str]
    commit_sha: Optional[str]
    commit_message: Optional[str]
    triggered_by: Optional[str]
    started_at: Optional[str]
    completed_at: Optional[str]
    duration_seconds: Optional[int]
    url: str


class PipelineProvider(ABC):
    """Abstract base class for CI platform providers."""

    def __init__(self, name: str, base_url: str, api_token: str, **kwargs):
        """Initialize provider."""
        self.name = name
        self.base_url = base_url.rstrip('/')
        self.api_token = api_token
        self.extra_config = kwargs

    def _request_base_url(self) -> str:
        return self.base_url

    def _client(self, *, timeout: float) -> httpx.AsyncClient:
        """Use the checked origin for every credential-bearing provider call."""
        return external_async_http_client(self._request_base_url(), timeout=timeout)

    @abstractmethod
    async def test_connection(self) -> bool:
        """Test connection to CI platform."""
        pass

    @abstractmethod
    async def get_projects(self) -> List[Project]:
        """Get list of projects/repositories."""
        pass

    @abstractmethod
    async def get_pipelines(self, project_key: str) -> List[Pipeline]:
        """Get list of pipelines/jobs for a project."""
        pass

    @abstractmethod
    async def trigger_pipeline(
        self,
        project_key: str,
        pipeline_key: str,
        branch: Optional[str] = None,
        parameters: Optional[Dict[str, Any]] = None,
    ) -> str:
        """Trigger a pipeline and return build number."""
        pass

    @abstractmethod
    async def get_build_status(
        self,
        project_key: str,
        pipeline_key: str,
        build_number: str,
    ) -> Build:
        """Get status of a specific build."""
        pass

    @abstractmethod
    async def get_logs(
        self,
        project_key: str,
        pipeline_key: str,
        build_number: str,
    ) -> str:
        """Get build logs."""
        pass

    @abstractmethod
    async def cancel_build(
        self,
        project_key: str,
        pipeline_key: str,
        build_number: str,
    ) -> bool:
        """Cancel a running build."""
        pass

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__} name={self.name}>"
