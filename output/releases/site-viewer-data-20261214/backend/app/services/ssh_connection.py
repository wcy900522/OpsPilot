"""SSH connection management service for terminal sessions."""
from __future__ import annotations

import io
import logging
import os
import threading
import time
from typing import Optional

import paramiko
from paramiko import SSHClient, AutoAddPolicy, RejectPolicy, RSAKey, ECDSAKey, Ed25519Key
from paramiko.ssh_exception import (
    AuthenticationException,
    SSHException,
    NoValidConnectionsError,
)

logger = logging.getLogger(__name__)

# Serialize known_hosts bookkeeping so concurrent first-time connections do not
# corrupt the shared file while paramiko rewrites it.
_KNOWN_HOSTS_LOCK = threading.Lock()


def get_known_hosts_path() -> str:
    """Return the project-level known_hosts file, creating it if necessary.

    Overridable via ``SSH_KNOWN_HOSTS_FILE``; defaults to ``<backend>/data/known_hosts``.
    The file must exist before ``SSHClient.load_host_keys`` is called, otherwise
    paramiko raises ``FileNotFoundError``.
    """
    path = os.environ.get("SSH_KNOWN_HOSTS_FILE", "").strip()
    if not path:
        backend_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        path = os.path.join(backend_root, "data", "known_hosts")
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    if not os.path.exists(path):
        # Create an empty store so the first connection can be trusted-on-first-use.
        open(path, "a").close()
    return path


def apply_tofu_host_key_policy(client: SSHClient, *, auto_add: bool = False) -> None:
    """Apply a trust-on-first-use (TOFU) host key policy to ``client``.

    Loads the project known_hosts file so paramiko can (a) accept and persist a
    host's key the first time it is seen and (b) raise ``BadHostKeyException`` if
    a previously trusted host presents a different key (MITM / key change). This
    replaces the previous blanket ``AutoAddPolicy`` that trusted every key
    silently. Unknown hosts are rejected by default; TOFU must be explicitly
    requested by a reviewed enrollment path.
    """
    try:
        with _KNOWN_HOSTS_LOCK:
            client.load_host_keys(get_known_hosts_path())
    except Exception as e:  # noqa: BLE001 - a missing trust store must fail closed
        raise SSHException("Could not load known_hosts for host-key verification") from e
    client.set_missing_host_key_policy(AutoAddPolicy() if auto_add else RejectPolicy())


def load_private_key(private_key: str):
    """Parse common OpenSSH private key formats."""
    last_error: Exception | None = None
    key_classes = [RSAKey, ECDSAKey, Ed25519Key]
    dss_key = getattr(paramiko, "DSSKey", None)
    if dss_key is not None:
        key_classes.append(dss_key)
    for key_cls in key_classes:
        try:
            return key_cls.from_private_key(io.StringIO(private_key))
        except Exception as exc:  # noqa: BLE001
            last_error = exc
    raise last_error or ValueError("Unsupported private key")


class SSHConnectionManager:
    """Manages SSH connections with connection pooling and auto-reconnect."""

    def __init__(
        self,
        host: str,
        port: int = 22,
        username: str = "root",
        password: Optional[str] = None,
        private_key: Optional[str] = None,
        host_candidates: Optional[list[str]] = None,
        timeout: int = 10,
        auto_add_policy: bool = False,
    ):
        """Initialize SSH connection manager.

        Args:
            host: Target host IP/hostname
            port: SSH port (default 22)
            username: SSH username
            password: SSH password (if password auth)
            private_key: SSH private key content (if key auth)
            timeout: Connection timeout in seconds
            auto_add_policy: Explicitly allow trust-on-first-use enrollment.
        """
        self.host = host
        self.host_candidates = self._normalize_hosts(host_candidates or [host])
        self.port = port
        self.username = username
        self.password = password
        self.private_key = private_key
        self.timeout = timeout
        self.auto_add_policy = auto_add_policy

        self.client: Optional[SSHClient] = None
        self.last_activity = time.time()
        self.connected = False

    @staticmethod
    def _normalize_hosts(hosts: list[str]) -> list[str]:
        """Return unique, non-empty SSH host candidates in priority order."""
        result: list[str] = []
        for host in hosts:
            value = (host or "").strip()
            if value and value not in result:
                result.append(value)
        return result

    def connect(self) -> bool:
        """Establish SSH connection.

        Returns:
            True if connection successful, False otherwise
        """
        last_error: Exception | None = None
        auth_kwargs = {"username": self.username, "timeout": self.timeout}

        try:
            if self.password:
                auth_kwargs["password"] = self.password
            elif self.private_key:
                auth_kwargs["pkey"] = load_private_key(self.private_key)
        except Exception as e:
            logger.error(f"Failed to parse SSH private key: {e}")
            self.connected = False
            return False

        for candidate in self.host_candidates:
            client: SSHClient | None = None
            try:
                client = SSHClient()
                # Trust-on-first-use: accept a new host key once and persist it;
                # a changed key for a known host raises BadHostKeyException.
                apply_tofu_host_key_policy(client, auto_add=self.auto_add_policy)

                client.connect(
                    candidate,
                    port=self.port,
                    banner_timeout=self.timeout,
                    auth_timeout=self.timeout,
                    look_for_keys=False,
                    allow_agent=False,
                    **auth_kwargs,
                )

                self.client = client
                self.host = candidate
                self.connected = True
                self.last_activity = time.time()
                logger.info(f"SSH connection established to {self.host}:{self.port}")
                return True

            except AuthenticationException as e:
                last_error = e
                logger.error(f"Authentication failed for {candidate}:{self.port}: {e}")
            except (SSHException, NoValidConnectionsError) as e:
                last_error = e
                logger.error(f"SSH connection failed for {candidate}:{self.port}: {e}")
            except Exception as e:
                last_error = e
                logger.error(f"Unexpected error during SSH connection to {candidate}:{self.port}: {e}")
            finally:
                if not self.connected:
                    try:
                        if client:
                            client.close()
                    except Exception:
                        pass

        if last_error:
            logger.error(f"All SSH connection candidates failed: {last_error}")
        self.connected = False
        return False

    def disconnect(self) -> None:
        """Close SSH connection."""
        if self.client:
            try:
                self.client.close()
            except Exception as e:
                logger.warning(f"Error closing SSH connection: {e}")
        self.connected = False
        logger.info(f"SSH connection closed to {self.host}:{self.port}")

    def is_connected(self) -> bool:
        """Check if connection is still alive."""
        if not self.connected or not self.client:
            return False

        try:
            # Test connection by sending keep-alive packet
            transport = self.client.get_transport()
            if transport is None:
                self.connected = False
                return False
            return transport.is_active()
        except Exception as e:
            logger.warning(f"Connection check failed: {e}")
            self.connected = False
            return False

    def ensure_connected(self) -> bool:
        """Ensure connection is active, reconnect if needed."""
        if not self.is_connected():
            logger.info("Reconnecting to SSH server...")
            self.disconnect()
            return self.connect()
        return True

    def execute_command(self, command: str) -> tuple[str, str, int]:
        """Execute command and return output.

        Args:
            command: Command to execute

        Returns:
            Tuple of (stdout, stderr, return_code)
        """
        if not self.ensure_connected():
            return "", "Connection failed", 1

        try:
            stdin, stdout, stderr = self.client.exec_command(command, timeout=30)
            out = stdout.read().decode("utf-8", errors="replace")
            err = stderr.read().decode("utf-8", errors="replace")
            code = stdout.channel.recv_exit_status()

            self.last_activity = time.time()
            return out, err, code

        except Exception as e:
            logger.error(f"Command execution failed: {e}")
            self.connected = False
            return "", str(e), 1

    def open_shell(self) -> Optional[paramiko.Channel]:
        """Open interactive shell channel.

        Returns:
            Channel object for interactive shell, or None if failed
        """
        if not self.ensure_connected():
            return None

        try:
            channel = self.client.invoke_shell(term="xterm-256color", width=120, height=40)
            self.last_activity = time.time()
            return channel
        except Exception as e:
            logger.error(f"Failed to open shell: {e}")
            self.connected = False
            return None

    def send_command(self, channel: paramiko.Channel, command: str) -> None:
        """Send command to shell channel.

        Args:
            channel: SSH channel
            command: Command to send (should include newline)
        """
        if channel and channel.closed is False:
            channel.send(command)
            self.last_activity = time.time()

    def receive_output(self, channel: paramiko.Channel, timeout: float = 0.1) -> Optional[str]:
        """Receive output from shell channel.

        Args:
            channel: SSH channel
            timeout: Receive timeout in seconds

        Returns:
            Output string, or None if no data
        """
        if not channel or channel.closed:
            return None

        try:
            chunks: list[bytes] = []
            total_bytes = 0
            while channel.recv_ready() and total_bytes < 65536:
                data = channel.recv(8192)
                if not data:
                    break
                chunks.append(data)
                total_bytes += len(data)
            if chunks:
                output = b"".join(chunks).decode("utf-8", errors="replace")
                self.last_activity = time.time()
                return output
            return None
        except Exception as e:
            logger.error(f"Error receiving output: {e}")
            return None

    def resize_terminal(self, channel: paramiko.Channel, width: int, height: int) -> None:
        """Resize terminal window.

        Args:
            channel: SSH channel
            width: Terminal width in columns
            height: Terminal height in rows
        """
        if channel and channel.closed is False:
            channel.resize_pty(width, height)
            self.last_activity = time.time()

    def get_idle_time(self) -> float:
        """Get idle time in seconds.

        Returns:
            Seconds since last activity
        """
        return time.time() - self.last_activity

    def is_idle(self, timeout: int = 600) -> bool:
        """Check if connection is idle.

        Args:
            timeout: Idle timeout in seconds (default 10 min)

        Returns:
            True if idle longer than timeout
        """
        return self.get_idle_time() > timeout

    def __repr__(self) -> str:
        status = "connected" if self.connected else "disconnected"
        return f"<SSHConnectionManager {self.username}@{self.host}:{self.port} {status}>"
