#!/usr/bin/env bash
set -euo pipefail

variant=${1:-${VARIANT:-v2}}
deployment=${2:-${DEPLOYMENT_NAME:-loyalty}}
namespace=${3:-${NAMESPACE:-rsoi-lab4}}
: "${BASE_URL:?Set BASE_URL to the Gateway Ingress URL}"
cd "$(dirname "$0")/.."
kube() {
  local delay
  for delay in 1 3 6; do
    kubectl -n "$namespace" "$@" && return 0
    sleep "$delay"
  done
  kubectl -n "$namespace" "$@"
}
work=$(mktemp -d)
restore=0
cleanup() {
  local rc=$?
  trap - EXIT
  if (( restore )); then
    kube scale deployment "$deployment" --replicas=1 &&
      kube rollout status "deployment/$deployment" --timeout=120s || rc=1
  fi
  rm -f "$work/env.json"
  rmdir "$work"
  exit "$rc"
}
trap cleanup EXIT
trap 'exit 130' INT TERM
cp "$variant/postman/environment.json" "$work/env.json"
run_folder() {
  newman run "$variant/postman/collection.json" --folder "$1" \
    --delay-request 100 --timeout-request 15000 --environment "$work/env.json" \
    --env-var "baseUrl=$BASE_URL" --export-environment "$work/env.json"
}
[[ $(kube get deployment "$deployment" -o jsonpath='{.spec.replicas}') == 1 ]] || {
  echo "Expected exactly one replica before failover tests" >&2
  exit 1
}
kube rollout status "deployment/$deployment" --timeout=120s
run_folder success
for step in 1 2 3 4; do
  if (( step % 2 )); then
    restore=1
    kube scale deployment "$deployment" --replicas=0
    kube wait --for=delete pod -l "app.kubernetes.io/name=$deployment" --timeout=120s
  else
    kube scale deployment "$deployment" --replicas=1
    kube rollout status "deployment/$deployment" --timeout=120s
    restore=0
  fi
  run_folder "step$step"
done
