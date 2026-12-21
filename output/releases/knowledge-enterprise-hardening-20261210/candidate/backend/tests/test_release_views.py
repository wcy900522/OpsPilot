"""Release workbench views filter before pagination and preserve data scope."""
import pytest

from app.models.application import Application
from app.models.environment import Environment
from app.models.release_process import ReleaseProcess
from app.models.user import User


@pytest.fixture
def releases(db):
    owner = User(username="release-view-owner", password_hash="x", role="viewer", is_active=True)
    other = User(username="release-view-other", password_hash="x", role="viewer", is_active=True)
    admin = User(username="release-view-admin", password_hash="x", role="admin", is_active=True)
    db.add_all([owner, other, admin])
    db.flush()
    statuses = ("pending", "executing", "success", "failed", "cancelled", "rolled_back")
    apps = []
    for index, user in enumerate((owner, other)):
        app = Application(name=f"release-view-{index}", code=f"rv-{index}", owner_id=user.id)
        db.add(app)
        db.flush()
        environment = Environment(application_id=app.id, name="prod")
        db.add(environment)
        db.flush()
        db.add_all(ReleaseProcess(application_id=app.id, environment_id=environment.id, created_by=user.id,
                                  release_type="standard", version=f"{index}-{status}", status=status)
                   for status in statuses)
        apps.append(app)
    db.commit()
    return owner, admin, apps


@pytest.mark.parametrize("view,statuses", [("all", {"pending", "executing", "success", "failed", "cancelled", "rolled_back"}),
    ("pending", {"pending"}), ("running", {"executing"}), ("finished", {"success", "failed", "cancelled", "rolled_back"})])
def test_release_view_is_applied_before_pagination(api_client, auth_header, releases, view, statuses):
    _, admin, _ = releases
    response = api_client.get('/api/releases/', params={"view": view, "page_size": 2}, headers=auth_header(admin))
    assert response.status_code == 200, response.text
    page = response.json()['data']
    assert page['total'] == len(statuses) * 2
    assert len(page['items']) == 2
    assert all(item['status'] in statuses for item in page['items'])


def test_release_view_keeps_application_ownership_scope(api_client, auth_header, releases):
    owner, _, apps = releases
    response = api_client.get('/api/releases/', params={"view": "finished"}, headers=auth_header(owner))
    assert response.status_code == 200, response.text
    page = response.json()['data']
    assert page['total'] == 4
    assert {item['application_id'] for item in page['items']} == {apps[0].id}
    assert api_client.get('/api/releases/', params={"view": "finished", "application_id": apps[1].id}, headers=auth_header(owner)).json()['data']['total'] == 0


def test_release_view_validates_input_and_preserves_legacy_status_filter(api_client, auth_header, releases):
    _, admin, _ = releases
    headers = auth_header(admin)
    assert api_client.get('/api/releases/', params={"view": "invalid"}, headers=headers).status_code == 422
    page = api_client.get('/api/releases/', params={"status": "failed"}, headers=headers).json()['data']
    assert page['total'] == 2 and all(item['status'] == 'failed' for item in page['items'])


def test_release_build_evidence_requires_exact_pipeline_and_application(db, releases):
    from app.api.cicd_and_release import _release_detail
    from app.models.ci_platform import CIPlatform, Pipeline
    from app.models.pipeline_build import PipelineBuild

    _, _, apps = releases
    release = db.query(ReleaseProcess).filter_by(application_id=apps[0].id).first()
    platform = CIPlatform(name='test', platform_type='jenkins', base_url='https://example.invalid', api_token='unused')
    db.add(platform)
    db.flush()
    for app in reversed(apps):
        pipeline = Pipeline(ci_platform_id=platform.id, application_id=app.id, name='test', pipeline_key=app.code)
        db.add(pipeline)
        db.flush()
        build = PipelineBuild(pipeline_id=pipeline.id, build_number='018', status='failed')
        db.add(build)
        db.flush()
        release.pipeline_id, release.build_number = pipeline.id, '018'
        assert _release_detail(db, release).build_id == (build.id if app.id == release.application_id else None)
    release.build_number = '18'
    assert _release_detail(db, release).build_id is None
