"""Coverage for resource-name-based application ownership matching.

These lock in the change from tag-only attribution to per-application name rules
(``Application.tags['name_patterns']``), which is the only mechanism that works
on clouds that cannot tag resources (京东/百度). instance_name is user-settable
everywhere, so a host named ``AI-Tools`` can be attributed even with no tags.
"""
from __future__ import annotations

import inspect
from types import SimpleNamespace

import pytest
from pydantic import ValidationError as PydanticValidationError

from app.api.applications import create_application, delete_application, update_application
from app.core.exceptions import ValidationError
from app.models.application import Application
from app.models.application_audit import ApplicationAuditLog
from app.models.cloud_account import CloudAccount
from app.models.cloud_resource import CloudResource
from app.models.enums import ResourceType, UserRole
from app.models.finops import ApplicationResourceBinding
from app.models.user import User
from app.schemas.application import ApplicationCreate, ApplicationUpdate
from app.services import finops_service as finops_module
from app.services.application_service import ApplicationService
from app.services.finops_service import FinOpsService, _AMBIGUOUS, _match_by_name
from app.utils import name_matching
from app.utils.name_matching import NamePatternValidationError, PreparedNameMatcher


# --------------------------------------------------------------------------- #
# Pure matcher: no DB, application stubs carry only .id and .tags
# --------------------------------------------------------------------------- #
def _app(app_id: int, patterns):
    return SimpleNamespace(id=app_id, tags={"name_patterns": patterns})


def test_exact_and_prefix_and_contains_glob():
    apps = [_app(1, ["AI-Tools*"]), _app(2, ["*payment*"])]
    # prefix glob
    hit, pattern = _match_by_name("AI-Tools-01", apps)
    assert hit is apps[0] and pattern == "AI-Tools*"
    # contains glob
    hit, _ = _match_by_name("svc-payment-prod", apps)
    assert hit is apps[1]
    # case-insensitive exact
    hit, _ = _match_by_name("ai-tools", [_app(3, ["AI-Tools"])])
    assert hit is not None and hit.id == 3


def test_regex_prefix():
    apps = [_app(1, ["re:^svc-.*"])]
    assert _match_by_name("SVC-abc", apps)[0] is apps[0]
    assert _match_by_name("web-abc", apps)[0] is None


def test_ambiguous_when_multiple_apps_match():
    apps = [_app(1, ["*tools*"]), _app(2, ["AI-*"])]
    hit, pattern = _match_by_name("AI-Tools", apps)
    assert hit is _AMBIGUOUS and pattern is None


def test_empty_name_or_no_patterns_is_no_match():
    assert _match_by_name("", [_app(1, ["*"])]) == (None, None)
    assert _match_by_name(None, [_app(1, ["*"])]) == (None, None)
    assert _match_by_name("anything", [_app(1, [])]) == (None, None)


def test_malformed_regex_does_not_raise():
    # An unbalanced group must be swallowed, not blow up the whole run.
    assert _match_by_name("abc", [_app(1, ["re:("])]) == (None, None)


def test_application_schema_normalizes_and_rejects_unsafe_patterns():
    payload = ApplicationCreate(
        name="AI Tools",
        code="ai-tools",
        tags={"owner": "platform", "name_patterns": [" AI-Tools* ", "ai-tools*"]},
    )
    assert payload.tags == {"owner": "platform", "name_patterns": ["AI-Tools*"]}

    for unsafe in (["*"], ["re:.*"], ["re:("]):
        with pytest.raises(PydanticValidationError):
            ApplicationUpdate(tags={"name_patterns": unsafe})


def test_application_rule_write_endpoints_require_explicit_rbac_permissions():
    expected = {
        create_application: "create",
        update_application: "update",
        delete_application: "delete",
    }
    for endpoint, action in expected.items():
        dependency = inspect.signature(endpoint).parameters["current_user"].default.dependency
        permission = dependency.rbac
        assert (permission["resource"], permission["action"]) == ("app", action)


def test_application_service_enforces_pattern_contract_for_internal_callers(db):
    owner = _owner(db)
    application = _application(db, name="Internal", code="internal", owner_id=owner.id)

    with pytest.raises(NamePatternValidationError):
        ApplicationService.update_application(
            db,
            application.id,
            tags={"name_patterns": ["*"]},
        )

    updated = ApplicationService.update_application(
        db,
        application.id,
        tags={"name_patterns": [" internal-* ", "INTERNAL-*"]},
    )
    assert updated.tags == {"name_patterns": ["internal-*"]}


def test_regex_execution_is_timeout_bounded(monkeypatch):
    matcher = PreparedNameMatcher([_app(1, ["re:(?:a|aa)+$"])])
    monkeypatch.setattr(name_matching, "REGEX_MATCH_TIMEOUT_SECONDS", 1e-9)

    result = matcher.match("a" * 256 + "!")

    assert not result.is_unique
    assert matcher.timed_out_patterns == [{"application_id": 1, "pattern": "re:(?:a|aa)+$"}]


# --------------------------------------------------------------------------- #
# Integration: auto_match_resource_bindings over tag-less (JD/Baidu) resources
# --------------------------------------------------------------------------- #
def _owner(db) -> User:
    user = User(username="owner", password_hash="x", role=UserRole.ADMIN.value, is_active=True)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _application(db, *, name: str, code: str, owner_id: int, patterns=None) -> Application:
    app = Application(
        name=name,
        code=code,
        owner_id=owner_id,
        criticality="standard",
        lifecycle_status="active",
        status="active",
        tags={"name_patterns": patterns} if patterns else None,
    )
    db.add(app)
    db.commit()
    db.refresh(app)
    return app


def _resource(db, *, cloud_type: str, instance_id: str, instance_name: str | None, tags=None) -> CloudResource:
    account = CloudAccount(name=f"acc-{instance_id}", cloud_type=cloud_type, access_key="ak", secret_key="sk", status="active")
    db.add(account)
    db.commit()
    resource = CloudResource(
        account_id=account.id,
        cloud_type=cloud_type,
        resource_type=ResourceType.ECS.value,
        instance_id=instance_id,
        instance_name=instance_name,
        region="cn-test",
        status="Running",
        inventory_state="active",
        tags=tags,
    )
    db.add(resource)
    db.commit()
    db.refresh(resource)
    return resource


def test_name_rule_binds_tagless_jdcloud_resource(db):
    owner = _owner(db)
    app = _application(db, name="AI-Tools", code="ai-tools", owner_id=owner.id, patterns=["AI-Tools*"])
    # 京东云 host with NO tags — only a custom instance_name.
    res = _resource(db, cloud_type="jdcloud", instance_id="ins-ndchupt0", instance_name="AI-Tools", tags=None)

    result = FinOpsService.auto_match_resource_bindings(db, user_id=owner.id)
    assert result["created"] == 1

    binding = db.query(ApplicationResourceBinding).filter_by(cloud_resource_id=res.id).one()
    assert binding.application_id == app.id
    assert binding.mapping_source == "name"
    assert binding.confidence == "pending"
    audit = db.query(ApplicationAuditLog).filter_by(action="finops_resource_binding_suggest").one()
    assert audit.detail["matched_pattern"] == "AI-Tools*"


def test_name_ambiguous_resource_is_skipped(db):
    owner = _owner(db)
    _application(db, name="AI", code="ai", owner_id=owner.id, patterns=["AI-*"])
    _application(db, name="Tools", code="tools", owner_id=owner.id, patterns=["*Tools*"])
    _resource(db, cloud_type="baidu", instance_id="ins-x", instance_name="AI-Tools", tags=None)

    result = FinOpsService.auto_match_resource_bindings(db, user_id=owner.id)
    assert result["created"] == 0
    assert result["ambiguous"] == 1


def test_resource_without_name_or_rule_is_not_bound(db):
    owner = _owner(db)
    _application(db, name="AI-Tools", code="ai-tools", owner_id=owner.id, patterns=["AI-Tools*"])
    _resource(db, cloud_type="jdcloud", instance_id="ins-empty", instance_name=None, tags=None)

    result = FinOpsService.auto_match_resource_bindings(db, user_id=owner.id)
    assert result["created"] == 0


def test_scoped_auto_match_still_detects_cross_application_ambiguity(db):
    owner = _owner(db)
    app = _application(db, name="AI", code="ai", owner_id=owner.id, patterns=["AI-*"])
    _application(db, name="Tools", code="tools", owner_id=owner.id, patterns=["*Tools*"])
    _resource(db, cloud_type="baidu", instance_id="ins-scoped", instance_name="AI-Tools")

    result = FinOpsService.auto_match_resource_bindings(
        db, user_id=owner.id, application_id=app.id
    )

    assert result["created"] == 0
    assert result["ambiguous"] == 1
    assert db.query(ApplicationResourceBinding).count() == 0


def test_global_auto_match_respects_allowed_application_scope(db):
    owner = _owner(db)
    allowed = _application(db, name="Allowed", code="allowed", owner_id=owner.id, patterns=["allowed-*"])
    blocked = _application(db, name="Blocked", code="blocked", owner_id=owner.id, patterns=["blocked-*"])
    _resource(db, cloud_type="jdcloud", instance_id="ins-allowed", instance_name="allowed-prod")
    _resource(db, cloud_type="jdcloud", instance_id="ins-blocked", instance_name="blocked-prod")

    result = FinOpsService.auto_match_resource_bindings(
        db, user_id=owner.id, allowed_application_ids={allowed.id}
    )

    assert result["created"] == 1
    binding = db.query(ApplicationResourceBinding).one()
    assert binding.application_id == allowed.id
    assert binding.application_id != blocked.id


def test_inactive_application_rules_do_not_match(db):
    owner = _owner(db)
    active = _application(db, name="Active", code="active", owner_id=owner.id, patterns=["shared-*"])
    inactive = _application(db, name="Inactive", code="inactive", owner_id=owner.id, patterns=["shared-*"])
    inactive.status = "archived"
    inactive.lifecycle_status = "archived"
    db.commit()
    _resource(db, cloud_type="jdcloud", instance_id="ins-active", instance_name="shared-prod")

    result = FinOpsService.auto_match_resource_bindings(db, user_id=owner.id)

    assert result["created"] == 1
    assert result["ambiguous"] == 0
    assert db.query(ApplicationResourceBinding).one().application_id == active.id


def test_mapping_priority_can_prefer_valid_governance_tag(db, monkeypatch):
    owner = _owner(db)
    name_app = _application(db, name="By Name", code="by-name", owner_id=owner.id, patterns=["resource-*"])
    tag_app = _application(db, name="By Tag", code="by-tag", owner_id=owner.id)
    resource = _resource(
        db,
        cloud_type="aliyun",
        instance_id="ins-priority",
        instance_name="resource-prod",
        tags={"ops:application": "by-tag"},
    )
    monkeypatch.setattr(finops_module, "MAPPING_PRIORITY", "tag")

    result = FinOpsService.auto_match_resource_bindings(db, user_id=owner.id)

    assert result["created"] == 1
    binding = db.query(ApplicationResourceBinding).filter_by(cloud_resource_id=resource.id).one()
    assert binding.application_id == tag_app.id
    assert binding.application_id != name_app.id
    assert binding.mapping_source == "tag"


def test_ambiguous_resource_is_not_counted_as_mappable_and_is_diagnosed(db):
    owner = _owner(db)
    _application(db, name="AI", code="ai", owner_id=owner.id, patterns=["AI-*"])
    _application(db, name="Tools", code="tools", owner_id=owner.id, patterns=["*Tools*"])
    _resource(db, cloud_type="baidu", instance_id="ins-quality", instance_name="AI-Tools")

    quality = FinOpsService.data_quality(db)
    findings = FinOpsService.efficiency_findings(db)

    assert quality["tag_compliance_rate"] == 0
    assert quality["counts"]["ambiguous_resources"] == 1
    mapping_finding = next(item for item in findings if item["type"] == "missing_ownership_mapping")
    assert "同时命中多个应用" in mapping_finding["evidence"]


def test_confirm_binding_rechecks_exclusive_ownership(db):
    owner = _owner(db)
    first = _application(db, name="First", code="first", owner_id=owner.id)
    second = _application(db, name="Second", code="second", owner_id=owner.id)
    resource = _resource(db, cloud_type="jdcloud", instance_id="ins-conflict", instance_name="conflict")
    pending = ApplicationResourceBinding(
        application_id=first.id,
        cloud_resource_id=resource.id,
        ownership_type="dedicated",
        mapping_source="name",
        confidence="pending",
        allocation_ratio=1,
    )
    peer = ApplicationResourceBinding(
        application_id=second.id,
        cloud_resource_id=resource.id,
        ownership_type="dedicated",
        mapping_source="name",
        confidence="pending",
        allocation_ratio=1,
    )
    db.add_all([pending, peer])
    db.commit()

    with pytest.raises(ValidationError, match="其他有效归属"):
        FinOpsService.confirm_binding(
            db,
            application_id=first.id,
            binding_id=pending.id,
            user_id=owner.id,
        )
