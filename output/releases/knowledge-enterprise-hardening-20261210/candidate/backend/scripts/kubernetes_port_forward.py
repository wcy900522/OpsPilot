"""Run a local-only kubectl port-forward from an encrypted cluster record."""
from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from app.database.session import SessionLocal
from app.models.k8s import K8sCluster
from app.services.helm_runner import HelmRunner


RESOURCE_PATTERN = re.compile(r"^(?:service|pod)/[a-z0-9](?:[-a-z0-9.]*[a-z0-9])?$")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cluster-id", type=int, required=True)
    parser.add_argument("--namespace", required=True)
    parser.add_argument("--resource", required=True)
    parser.add_argument("--local-port", type=int, required=True)
    parser.add_argument("--remote-port", type=int, required=True)
    parser.add_argument("--listen-host", default="127.0.0.1")
    args = parser.parse_args()

    kubectl = shutil.which("kubectl")
    if kubectl is None:
        raise SystemExit("kubectl is not installed")
    if not RESOURCE_PATTERN.fullmatch(args.resource):
        raise SystemExit("resource must be service/<name> or pod/<name>")
    if not re.fullmatch(r"[a-z0-9](?:[-a-z0-9]*[a-z0-9])?", args.namespace):
        raise SystemExit("invalid namespace")
    if args.listen_host != "127.0.0.1":
        raise SystemExit("managed integration tunnels may only listen on 127.0.0.1")
    for port in (args.local_port, args.remote_port):
        if port < 1 or port > 65535:
            raise SystemExit("port is outside the valid range")

    with SessionLocal() as db:
        cluster = db.get(K8sCluster, args.cluster_id)
        if cluster is None:
            raise SystemExit(f"Kubernetes cluster {args.cluster_id} does not exist")
        db.expunge(cluster)

    with tempfile.TemporaryDirectory(prefix="opspilot-kubectl-") as temporary:
        root = Path(temporary)
        os.chmod(root, 0o700)
        kubeconfig = root / "kubeconfig.yaml"
        HelmRunner._write_private(kubeconfig, HelmRunner._kubeconfig(cluster))
        command = [
            kubectl,
            "--kubeconfig", str(kubeconfig),
            "--namespace", args.namespace,
            "port-forward", args.resource,
            f"{args.local_port}:{args.remote_port}",
            "--address", args.listen_host,
        ]
        completed = subprocess.run(
            command,
            stdin=subprocess.DEVNULL,
            env={
                "HOME": temporary,
                "PATH": "/usr/local/bin:/usr/bin:/bin",
                "LANG": os.environ.get("LANG", "C.UTF-8"),
            },
            check=False,
        )
        raise SystemExit(completed.returncode)


if __name__ == "__main__":
    main()
