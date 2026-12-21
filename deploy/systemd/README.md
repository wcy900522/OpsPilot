# Native systemd services

Run `sudo bash deploy/systemd/prepare-opspilot-user.sh` from the repository before installing or restarting the OpsPilot units. The script creates the `opspilot` system account, keeps `backend/.env` owned by root and readable by the service group, and gives that account ownership of `backend/data` for the audit outbox, SSH host keys, and exports. It refuses symlinks in the data tree before changing ownership.

Install the units, reload systemd, and restart application services in the deployment window. Confirm `systemctl show -p User -p Group infracontrolhub-api infracontrolhub-scheduler opspilot-argocd-tunnel` reports `opspilot`, and verify API, scheduler heartbeat, audit spool delivery, SSH host-key loading, and the optional Argo CD tunnel. Do not run the preparation script against an unreviewed production data tree; it changes ownership recursively under `backend/data`.

The knowledge backup timers use the same restricted account. Install PostgreSQL 16 client tools, prepare the local backup directory, install the two services and timers, and verify one backup plus an isolated restore before enabling them:

```bash
sudo apt-get install postgresql-client-16
sudo install -d -o opspilot -g opspilot -m 0700 backend/data/knowledge-backups
sudo install -m 0644 deploy/systemd/opspilot-knowledge-backup.service /etc/systemd/system/
sudo install -m 0644 deploy/systemd/opspilot-knowledge-backup.timer /etc/systemd/system/
sudo install -m 0644 deploy/systemd/opspilot-knowledge-restore-check.service /etc/systemd/system/
sudo install -m 0644 deploy/systemd/opspilot-knowledge-restore-check.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl start opspilot-knowledge-backup.service
sudo systemctl start opspilot-knowledge-restore-check.service
sudo systemctl enable --now opspilot-knowledge-backup.timer opspilot-knowledge-restore-check.timer
```

The backup timer runs daily at 02:30 Shanghai time with a 30-day default local retention. The restore-check timer runs Sundays at 04:00. Inspect `backend/data/knowledge-backups/knowledge-backup-status.json` after each run. See the [knowledge-center operations runbook](../../docs/operations/knowledge-center-runbook.md) for consistency guarantees, failure handling and recovery boundaries.

These units use `ProtectSystem=strict`, `PrivateTmp=true`, `NoNewPrivileges=true`, and a restrictive umask. API and scheduler may write only to `backend/data`; the Argo CD tunnel writes its kubeconfig only in its private temporary directory.
