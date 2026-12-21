from app.api import kubernetes_center
from app.models.k8s import K8sCluster
from app.models.kubernetes_access import KubernetesAccessGrant
from app.models.permission import Permission
from app.models.role import Role
from app.models.user import User


def test_event_query_requires_authorized_namespace_before_gateway(db, api_client, auth_header, monkeypatch):
    permission = Permission(name='read', code='k8s:read', resource='k8s', action='read')
    role = Role(name='event reader', code='event-reader', permissions=[permission])
    user = User(username='event-reader', role=role.code, password_hash='x', is_active=True)
    cluster = K8sCluster(name='event-evidence', api_server='https://example.invalid', token='fixture', status='active')
    db.add_all([role, user, cluster]); db.flush()
    db.add(KubernetesAccessGrant(cluster_id=cluster.id, namespace='east', user_id=user.id)); db.commit()
    calls = []

    class Gateway(kubernetes_center.KubernetesGateway):
        def __init__(self, cluster):
            calls.append(cluster.id)

        async def __aenter__(self): return self
        async def __aexit__(self, *_): pass

        async def list_resources(self, key, **params):
            assert (key, params['namespace'], params['field_selector'], params['continue_token']) == ('events', 'east', 'involvedObject.uid=a', 'p2')
            return {'items': [], 'continue_token': None}

    monkeypatch.setattr(kubernetes_center, 'KubernetesGateway', Gateway)
    path = f'/api/kubernetes/clusters/{cluster.id}/resources/events'
    headers = auth_header(user)
    params = {'field_selector':'involvedObject.uid=a', 'continue_token':'p2'}
    assert api_client.get(path, headers=headers, params=params).status_code == 422
    assert api_client.get(path, headers=headers, params={**params,'namespace':'west'}).status_code == 403
    assert calls == []
    response = api_client.get(path, headers=headers, params={**params,'namespace':'east'})
    assert response.status_code == 200, response.text
    assert response.json()['data']['items'] == [] and calls == [cluster.id]
