from sqlalchemy import select

from app.models.operations import OpsHostCredential, OpsWindowsManagement
from app.models.permission import Permission
from app.models.role import Role
from app.services.credential_encryption import CredentialEncryptionService
from test_ops_resource_access import _grant, _resource, _user


def test_shared_credentials_bind_rotate_and_enforce_scope(db, api_client, auth_header):
    manager = _user(db)
    db.add(Role(name="Host manager", code=manager.role, permissions=[
        Permission(name="Manage credentials", code="ops:credential_manage", resource="ops", action="credential_manage")]))
    db.commit()
    api_client.headers.update(auth_header(manager))
    a, b = _resource(db, "a"), _resource(db, "b")
    _grant(db, subject_type="user", subject_id=manager.id, resource_id=a.id, permission="admin")
    base = "/api/ops/shared-ssh"
    payload = {"name":"team", "username":"ops", "auth_type":"password", "secret":"fixture-one"}
    profile = api_client.post(base, json=payload)
    assert profile.status_code == 200
    profile_id = profile.json()["data"]["id"]
    assert "fixture-one" not in api_client.get(base).text
    binding = {"resource_ids":[a.id,b.id], "port":2222}
    path = f"{base}/{profile_id}"
    assert api_client.post(path + "/bindings", json=binding).status_code == 403
    assert not db.scalars(select(OpsHostCredential)).all()
    _grant(db, subject_type="user", subject_id=manager.id, resource_id=b.id, permission="admin")
    for _ in range(2):
        assert api_client.post(path + "/bindings", json=binding).status_code == 200
    rows = db.scalars(select(OpsHostCredential)).all()
    assert len(rows) == 2
    assert {row.resource_id for row in rows} == {a.id,b.id}
    assert all(row.shared_ssh_id == profile_id and row.ssh_port == 2222 and row.password_encrypted is None for row in rows)
    assert api_client.delete(path).status_code == 409
    assert api_client.put(path + "/secret", json={"secret":"fixture-two"}).status_code == 200
    db.expire_all()
    cipher = CredentialEncryptionService()
    assert all(cipher.decrypt(row.secret_source.password_encrypted) == "fixture-two" for row in rows)
    assert len(cipher.rotate_key("new-fixture-master-key",db)["ops_shared_ssh_credentials"]) == 1


def test_rdp_page_metadata_and_download_require_terminal_scope(db, api_client, auth_header, monkeypatch):
    from app.core.config import settings

    user = _user(db)
    db.add(Role(name="Windows operator", code=user.role, permissions=[
        Permission(name="Windows", code="ops:windows_manage", resource="ops", action="windows_manage")]))
    resource = _resource(db,"windows")
    resource.os_type = "windows"
    resource.private_ip = "192.0.2.3"
    resource.instance_name = "验收主机"
    credential = OpsHostCredential(resource_id=resource.id, username="test",domain="corp",protocol="rdp")
    db.add(credential)
    db.flush()
    db.add(OpsWindowsManagement(resource_id=resource.id, credential_id=credential.id, management_type="rdp",rdp_port=3391))
    db.commit()
    path = f"/api/windows/rdp/{resource.id}"
    api_client.headers.update(auth_header(user))
    assert api_client.get(path).status_code == api_client.get(path+"/file").status_code == 403
    _grant(db,subject_type="user",subject_id=user.id,resource_id=resource.id,permission="terminal")
    assert api_client.get(path).json()["data"]["browser_url"] is None
    monkeypatch.setattr(settings,"rdp_gateway_base_url","https://gateway.example/guacamole/")
    monkeypatch.setattr(settings,"rdp_gateway_connections",{resource.id:"client-id"})
    assert api_client.get(path).json()["data"]["browser_url"] == "https://gateway.example/guacamole/#/client/client-id"
    file = api_client.get(path+"/file")
    assert file.status_code == 200
    assert "full address:s:192.0.2.3:3391" in file.text
    assert "username:s:corp\\test" in file.text
    assert "prompt for credentials:i:1" in file.text
    assert "filename*=UTF-8''" in file.headers["content-disposition"]


def test_custom_winrm_transport_and_protocol_specific_probe(db, api_client, auth_header, monkeypatch):
    from types import SimpleNamespace
    import sys
    from app.services.windows_management_service import WindowsManagementService

    user = _user(db, "admin")
    resource = _resource(db, "windows-ports")
    resource.os_type = "windows"
    resource.private_ip = "192.0.2.17"
    db.commit()
    api_client.headers.update(auth_header(user))
    def create(protocol, port):
        r = api_client.post("/api/ops/credentials", json={
            "resource_id":resource.id, "username":protocol, "password":"fixture-only", "auth_type":"password",
            "protocol":protocol, "port":port, "winrm_https":True})
        assert r.status_code == 200
        return r.json()["data"]["id"]
    rdp = create("rdp",13389)
    win = create("winrm",15986)
    seen = []
    monkeypatch.setattr(WindowsManagementService,"_tcp_check",lambda self,host,port:seen.append(port))
    def session(url,**kwargs):
        seen.append(url)
        return SimpleNamespace(run_cmd=lambda *_:SimpleNamespace(status_code=0,std_out=b"fixture"))
    monkeypatch.setitem(sys.modules,"winrm",SimpleNamespace(Session=session))
    def probe(i):
        r=api_client.post(f"/api/ops/credentials/{i}/test-connection")
        assert r.status_code == 200 and r.json()["data"]["success"]
    probe(rdp)
    probe(win)
    assert seen == [13389,15986,"https://192.0.2.17:15986/wsman"]
    assert api_client.put(f"/api/ops/credentials/{rdp}", json={"port":23389}).status_code==200
    assert "192.0.2.17:23389" in api_client.get(f"/api/windows/rdp/{resource.id}/file").text
    assert api_client.put(f"/api/ops/credentials/{win}", json={"port":25985,"winrm_https":False}).status_code==200
    probe(win)
    assert seen[-1]=="http://192.0.2.17:25985/wsman"
    assert api_client.put(f"/api/ops/credentials/{win}",json={"port":65536}).status_code==422
