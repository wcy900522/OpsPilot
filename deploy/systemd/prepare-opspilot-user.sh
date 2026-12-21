#!/usr/bin/env bash
# Prepare the dedicated account before installing the native systemd units.
set -euo pipefail

if [[ ${EUID} -ne 0 ]]; then
    echo "Run as root to prepare the OpsPilot service account" >&2
    exit 1
fi

backend_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)/backend"
env_file="${backend_dir}/.env"
data_dir="${backend_dir}/data"

if [[ ! -f "${env_file}" || -L "${env_file}" ]]; then
    echo "Expected a regular backend/.env before changing service ownership" >&2
    exit 1
fi
if [[ -L "${data_dir}" ]]; then
    echo "backend/data must not be a symlink" >&2
    exit 1
fi
if [[ -d "${data_dir}" ]] && [[ -n "$(find "${data_dir}" -type l -print -quit)" ]]; then
    echo "backend/data contains a symlink; inspect it before changing ownership" >&2
    exit 1
fi

if ! getent group opspilot >/dev/null; then
    groupadd --system opspilot
fi
if ! id opspilot >/dev/null 2>&1; then
    useradd --system --gid opspilot --home-dir "${data_dir}" --shell /usr/sbin/nologin opspilot
fi
if [[ "$(id -u opspilot)" -eq 0 || "$(id -gn opspilot)" != opspilot ]]; then
    echo "Existing opspilot account has an unexpected UID or primary group" >&2
    exit 1
fi
group_gid="$(getent group opspilot | cut -d: -f3)"
group_members="$(getent group opspilot | cut -d: -f4)"
if [[ -n "${group_members}" && "${group_members}" != opspilot ]] || \
   getent passwd | awk -F: -v gid="${group_gid}" '$4 == gid && $1 != "opspilot" { found=1 } END { exit !found }'; then
    echo "opspilot group has another member; refusing to grant access to .env" >&2
    exit 1
fi

# Keep secrets root-owned, readable only by the service group.
chown root:opspilot "${env_file}"
chmod 0640 "${env_file}"
install -d -o opspilot -g opspilot -m 0700 "${data_dir}"
chown -R opspilot:opspilot "${data_dir}"
chmod 0700 "${data_dir}"
if [[ -d "${data_dir}/audit-spool" ]]; then
    chmod 0700 "${data_dir}/audit-spool"
fi
if [[ -f "${data_dir}/known_hosts" ]]; then
    chmod 0600 "${data_dir}/known_hosts"
fi

echo "OpsPilot native service account and data permissions are ready"
