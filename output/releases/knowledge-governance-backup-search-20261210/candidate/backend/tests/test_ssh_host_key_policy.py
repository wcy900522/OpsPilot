"""Fail-closed SSH host key policy regression coverage."""
import pytest
from paramiko import RejectPolicy
from paramiko.ssh_exception import SSHException

from app.services import ssh_connection
from app.services.ssh_connection import SSHConnectionManager, apply_tofu_host_key_policy


class _Client:
    def __init__(self, failure: Exception | None = None):
        self.failure = failure
        self.policy = None

    def load_host_keys(self, _path):
        if self.failure:
            raise self.failure

    def set_missing_host_key_policy(self, policy):
        self.policy = policy


def test_known_hosts_load_failure_rejects_connection_setup(monkeypatch):
    monkeypatch.setattr(ssh_connection, "get_known_hosts_path", lambda: "/unreadable/known_hosts")
    client = _Client(failure=OSError("permission denied"))
    with pytest.raises(SSHException, match="Could not load known_hosts"):
        apply_tofu_host_key_policy(client)
    assert client.policy is None


def test_unknown_hosts_are_rejected_by_default(monkeypatch, tmp_path):
    known_hosts = tmp_path / "known_hosts"
    known_hosts.touch()
    monkeypatch.setattr(ssh_connection, "get_known_hosts_path", lambda: str(known_hosts))
    client = _Client()
    apply_tofu_host_key_policy(client)
    assert isinstance(client.policy, RejectPolicy)
    assert SSHConnectionManager("server.example").auto_add_policy is False
