"""CI Provider factory - creates appropriate provider based on platform type."""
from app.providers.ci.base import PipelineProvider
from app.providers.ci.argocd import ArgoCDProvider
from app.providers.ci.jenkins import JenkinsProvider
from app.providers.ci.gitlab import GitLabProvider
from app.providers.ci.github import GitHubActionsProvider
from app.core.exceptions import AppException


class ProviderFactory:
    """Factory for creating CI providers."""

    _providers = {
        "jenkins": JenkinsProvider,
        "gitlab": GitLabProvider,
        "gitlab_ci": GitLabProvider,
        "github": GitHubActionsProvider,
        "github_actions": GitHubActionsProvider,
        "argocd": ArgoCDProvider,
    }

    @staticmethod
    def create_provider(
        platform_type: str,
        name: str,
        base_url: str,
        api_token: str,
        **kwargs,
    ) -> PipelineProvider:
        """Create a provider instance."""
        provider_class = ProviderFactory._providers.get(platform_type.lower())
        if not provider_class:
            raise AppException(
                400,
                f"不支持的 CI 平台类型: {platform_type}. 支持的类型: {', '.join(ProviderFactory._providers.keys())}",
            )

        return provider_class(name=name, base_url=base_url, api_token=api_token, **kwargs)

    @staticmethod
    def get_supported_platforms() -> list[str]:
        """Get list of supported platform types."""
        return list(ProviderFactory._providers.keys())
