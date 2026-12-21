set -euo pipefail
root=/work/my_cmdb/cloudcmdb
release=$root/output/releases/site-viewer-data-20261214
previous=$root/output/releases/site-viewer-20261214
backup=/work/my_cmdb/backups/site-viewer-data-20261214
override=/etc/systemd/system/infracontrolhub-api.service.d/site-viewer.conf
cd "$root"
ready() {
    curl -fs --max-time 5 --noproxy '*' -H 'Host: 129.211.221.190' http://127.0.0.1/api/health/ready | python3 -c 'import json,sys;sys.exit(json.loads(sys.stdin.read() or "{}").get("data",{}).get("status")!="healthy")'
}
activate() {
    install -m 0644 "$1" "$override.next"
    mv -T "$override.next" "$override"
    systemctl daemon-reload
    test "$(systemctl show -p WorkingDirectory --value infracontrolhub-api)" = "$2/backend"
    systemctl restart infracontrolhub-api
    for attempt in {1..60}; do
        if ready && test "$(readlink -f /proc/$(systemctl show -p MainPID --value infracontrolhub-api)/cwd)" = "$2/backend"; then
            echo "API ready $2"
            return 0
        fi
        sleep 2
    done
    return 1
}
rollback() {
    trap - EXIT
    if cmp -s "$override" "$backup/new.conf" && cmp -s frontend/dist/index.html "$backup/dist/index.html"; then
        activate "$backup/site-viewer.conf" "$previous"
    fi
    exit 1
}
ready
for service in nginx infracontrolhub-api infracontrolhub-scheduler; do systemctl is-active --quiet "$service"; done
cmp "$override" "$backup/site-viewer.conf"
cmp frontend/dist/index.html "$backup/dist/index.html"
test "$(systemctl show -p WorkingDirectory --value infracontrolhub-api)" = "$previous/backend"
(cd "$previous" && sha256sum --quiet -c "$backup/previous-source.sha256")
(cd "$release" && sha256sum --quiet -c "$backup/candidate-source.sha256")
(cd "$release/dist" && sha256sum --quiet -c "$backup/candidate.sha256")
printf '[Service]\nWorkingDirectory=%s/backend\n' "$release" > "$backup/new.conf"
trap rollback EXIT
activate "$backup/new.conf" "$release"
python3 "$release/publish.py"
trap - EXIT
