"""Start one unprivileged JIT runner for the queued trusted master deployment."""
import argparse
import json
import subprocess
import time

REPO = "kkochiyan/lab4-template"
KUBE = ["kubectl", "--context", "yc-rsoi-lab4", "-n", "rsoi-lab4"]


def github(path, body=None):
    cmd = ["gh", "api", f"repos/{REPO}/{path}"]
    if body is not None:
        cmd += ["--method", "POST", "--input", "-"]
    result = subprocess.check_output(cmd, input=json.dumps(body).encode() if body else None)
    return json.loads(result)


def check_run(run_id):
    run = github(f"actions/runs/{run_id}")
    if not (run["event"] in ("push", "workflow_dispatch")
            and run["head_branch"] == "master"
            and run["head_repository"]["full_name"] == REPO
            and run["path"] == ".github/workflows/classroom.yml"
            and run["head_sha"] == github("commits/master")["sha"]):
        raise SystemExit("Expected the current master workflow in the lab fork")
    label = f"lab4-{run_id}-{run['run_attempt']}"
    jobs = github(f"actions/runs/{run_id}/jobs")["jobs"]
    if not any(j["name"] == "Autograding" and j["status"] == "queued"
               and j["labels"] == [label] for j in jobs):
        raise SystemExit("Autograding must be queued for " + label)
    return label


def job(name):
    container = {
        "name": "runner",
        "image": "ghcr.io/actions/actions-runner:2.339.0",
        "command": ["/bin/bash", "-ec", """
            umask 077
            mkfifo /tmp/jit
            IFS= read -r config < /tmp/jit
            rm /tmp/jit
            exec ./run.sh --jitconfig "$config"
        """],
        "securityContext": {"allowPrivilegeEscalation": False, "capabilities": {"drop": ["ALL"]}},
        "resources": {"requests": {"cpu": "200m", "memory": "384Mi"},
                      "limits": {"cpu": "1", "memory": "1536Mi"}},
        "volumeMounts": [{"name": "ca", "mountPath": "/var/run/lab4", "readOnly": True}],
    }
    spec = {
        "restartPolicy": "Never", "automountServiceAccountToken": False,
        "enableServiceLinks": False, "containers": [container],
        "securityContext": {"runAsNonRoot": True, "runAsUser": 1001,
                            "seccompProfile": {"type": "RuntimeDefault"}},
        "volumes": [{"name": "ca", "configMap": {"name": "kube-root-ca.crt"}}],
    }
    return {"apiVersion": "batch/v1", "kind": "Job", "metadata": {"name": name},
            "spec": {"backoffLimit": 0, "activeDeadlineSeconds": 1650,
                     "ttlSecondsAfterFinished": 60, "template": {"spec": spec}}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_id", type=int)
    args = parser.parse_args()
    name = check_run(args.run_id)
    subprocess.run(KUBE + ["create", "-f", "-"], input=json.dumps(job(name)).encode(), check=True)
    try:
        for _ in range(45):
            pods = json.loads(subprocess.check_output(KUBE + [
                "get", "pods", "-l", f"job-name={name}", "-o", "json"]))["items"]
            if pods and pods[0]["status"]["phase"] == "Running":
                pod = pods[0]["metadata"]["name"]
                break
            time.sleep(2)
        else:
            raise SystemExit("Runner pod did not start")
        if check_run(args.run_id) != name:
            raise SystemExit("Workflow attempt changed")
        jit = github("actions/runners/generate-jitconfig",
                     {"name": name, "runner_group_id": 1, "labels": [name], "work_folder": "_work"})
        # The JIT registration never goes into a manifest, log or local file.
        subprocess.run(KUBE + ["exec", "-i", pod, "--", "sh", "-c", "cat > /tmp/jit"],
                       input=(jit["encoded_jit_config"] + "\n").encode(), check=True, timeout=30)
    except BaseException:
        subprocess.run(KUBE + ["delete", "job", name, "--wait=false"], check=False)
        raise
    print(f"One-shot runner started for {name}")


if __name__ == "__main__":
    main()
