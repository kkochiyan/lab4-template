#!/usr/bin/env bash
# Run only from the operator's Mac. Never export the local user credentials.
set -euo pipefail
cd "$(dirname "$0")/.."
repo=kkochiyan/lab4-template
[[ $(gh api user --jq .login) == kkochiyan ]]
[[ $(gh repo view "$repo" --json viewerPermission --jq .viewerPermission) == ADMIN ]]
k=(kubectl --context yc-rsoi-lab4 -n rsoi-lab4)
"${k[@]}" apply -f k8s/ci.yaml
umask 077
cfg=$(mktemp)
trap 'rm -f "$cfg"' EXIT
python3 - "$cfg" <<'PY'
import json, subprocess, sys
def kubectl(*args):
    return subprocess.check_output(["kubectl", "--context", "yc-rsoi-lab4", "-n", "rsoi-lab4", *args], text=True).strip()
def field(name):
    value = kubectl("config", "view", "--minify", "--flatten", "--raw",
                    "-o", "jsonpath={.clusters[0].cluster." + name + "}")
    if not value:
        raise ValueError(name)
    return value
cluster = {key: field(key) for key in ["server", "certificate-authority-data"]}
token = kubectl("create", "token", "lab4-ci", "--duration=6h")
config = {
    "apiVersion": "v1", "kind": "Config", "current-context": "lab4",
    "clusters": [{"name": "lab4", "cluster": cluster}],
    "contexts": [{"name": "lab4", "context": {"cluster": "lab4", "user": "ci", "namespace": "rsoi-lab4"}}],
    "users": [{"name": "ci", "user": {"token": token}}],
}
with open(sys.argv[1], "w") as out:
    json.dump(config, out)
PY
kubectl --kubeconfig "$cfg" get deployments
gh secret set KUBE_CONFIG --repo "$repo" < "$cfg"
