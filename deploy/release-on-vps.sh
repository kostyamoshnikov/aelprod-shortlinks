#!/usr/bin/env bash
set -euo pipefail
umask 022

sha=${1:-}
upload=${2:-}
if [[ ! $sha =~ ^[0-9a-f]{40}$ || ! $upload =~ ^aelprod-[0-9]+-[0-9]+\.tar\.gz$ ]]; then
    echo 'Invalid release commit or archive name.' >&2
    exit 2
fi

root=/opt/aelprod/github
archive=$root/$upload
test -f "$archive"
mkdir -p "$root/releases"
exec 9>"$root/deploy.lock"
flock 9

stage=$(mktemp -d "$root/.switch.XXXXXX")
release=$(mktemp -d "$root/releases/$sha.XXXXXX")
previous=$(readlink "$root/current" || true)
activated=0

switch_to() {
    ln -s -- "$1" "$stage/current"
    mv -Tf -- "$stage/current" "$root/current"
}

finish() {
    local status=$?
    trap - EXIT
    set +e
    if (( status != 0 )); then
        if (( activated )); then
            if [[ -n $previous ]]; then
                if switch_to "$previous" && sudo -n /usr/bin/systemctl restart aelprod.service; then
                    echo 'Restored the previous release.' >&2
                else
                    echo 'Rollback failed. Check aelprod.service on the VPS.' >&2
                fi
            else
                rm -f -- "$root/current"
                sudo -n /usr/bin/systemctl stop aelprod.service
            fi
        fi
        if [[ $(readlink "$root/current") != "$release" ]]; then
            rm -rf -- "$release"
        fi
    fi
    rm -f -- "$archive"
    rm -rf -- "$stage"
    exit "$status"
}
trap finish EXIT
trap 'exit 129' HUP
trap 'exit 130' INT
trap 'exit 143' TERM

chmod 755 "$release"
tar -xzf "$archive" --no-same-owner --no-same-permissions -C "$release"
test -f "$release/service.py"
python3 -m venv "$release/.venv"
"$release/.venv/bin/python" -m pip install --disable-pip-version-check -r "$release/requirements.txt"

switch_to "$release"
activated=1
sudo -n /usr/bin/systemctl restart aelprod.service
for ((attempt = 0; attempt < 20; attempt++)); do
    if curl -fsS --max-time 2 http://127.0.0.1:8765/healthz >/dev/null 2>&1; then
        printf 'AELPROD is running at commit %s\n' "$sha"
        exit 0
    fi
    sleep 1
done

echo 'Health check failed.' >&2
exit 1
