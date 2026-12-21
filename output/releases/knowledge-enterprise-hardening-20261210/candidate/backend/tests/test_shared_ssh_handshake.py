"""Exercise the terminal's real SSH handshake against two loopback fixtures."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from io import StringIO
import socket
from threading import Event

import paramiko
from sqlalchemy import select

from app.api.terminal import ws_manager
from app.models.operations import OpsHostCredential
from test_ops_resource_access import _resource, _user


def test_one_private_key_connects_to_two_hosts(db, api_client, auth_header, tmp_path, monkeypatch):
    user = _user(db, "admin")
    api_client.headers.update(auth_header(user))
    identity = paramiko.RSAKey.generate(2048)
    key_text = StringIO()
    identity.write_private_key(key_text)
    profile = api_client.post("/api/ops/shared-ssh", json={
        "name":"pair", "username":"fixture", "auth_type":"private_key", "secret":key_text.getvalue(),
    })
    assert profile.status_code == 200
    profile_id = profile.json()["data"]["id"]
    known_hosts = paramiko.HostKeys()
    store = tmp_path / "known_hosts"
    monkeypatch.setenv("SSH_KNOWN_HOSTS_FILE", str(store))

    class PublicKeyOnly(paramiko.ServerInterface):
        def check_auth_publickey(self, username, key):
            if username == "fixture" and key == identity:
                return paramiko.AUTH_SUCCESSFUL
            return paramiko.AUTH_FAILED

    def serve(listener, server_key, done):
        client, _ = listener.accept()
        with paramiko.Transport(client) as transport:
            transport.add_server_key(server_key)
            transport.start_server(server=PublicKeyOnly())
            done.wait(12)

    with ExitStack() as cleanup, ThreadPoolExecutor(max_workers=2) as threads:
        for index in (1, 2):
            resource = _resource(db, f"ssh-loopback-{index}")
            resource.private_ip = "127.0.0.1"
            db.commit()
            listener = cleanup.enter_context(socket.socket())
            listener.settimeout(12)
            listener.bind(("127.0.0.1", 0))
            listener.listen()
            port = listener.getsockname()[1]
            hostkey = paramiko.RSAKey.generate(2048)
            known_hosts.add(f"[127.0.0.1]:{port}", hostkey.get_name(), hostkey)
            known_hosts.save(str(store))
            r = api_client.post(f"/api/ops/shared-ssh/{profile_id}/bindings",
                                json={"resource_ids":[resource.id],"port":port})
            assert r.status_code == 200
            credential = db.scalar(select(OpsHostCredential).where(OpsHostCredential.resource_id == resource.id))
            res = api_client.post("/api/ops/terminal/connect",params={"resource_id":resource.id,"credential_id":credential.id})
            assert res.status_code == 200
            session = ws_manager.sessions.pop(res.json()["data"]["session_id"])
            done = Event()
            server = threads.submit(serve, listener, hostkey, done)
            try:
                assert session.ssh_manager.connect()
                assert session.ssh_manager.client.get_transport().is_authenticated()
            finally:
                done.set()
                session.ssh_manager.disconnect()
                server.result(timeout=15)
