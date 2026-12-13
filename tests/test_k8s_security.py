"""Every pod in the k8s manifests runs as an unprivileged user.

A security scanner flags a container that may run as root. The app images set
their own uid, but a third-party image such as ollama defaults to root, so the
manifest has to say runAsNonRoot itself. A volume mounted under /root would
then be out of reach, which is why that path is checked too.
"""

from pathlib import Path

import pytest
import yaml

K8S = Path(__file__).resolve().parent.parent / "k8s"
TEMPLATED = {"Deployment", "StatefulSet", "DaemonSet", "Job"}


def _pod_spec(doc: dict) -> dict | None:
    """The pod spec a workload creates, or None for a kind that runs no pod."""
    kind = doc.get("kind")
    if kind in TEMPLATED:
        return doc["spec"]["template"]["spec"]
    if kind == "CronJob":
        return doc["spec"]["jobTemplate"]["spec"]["template"]["spec"]
    if kind == "Pod":
        return doc["spec"]
    return None


def _pods() -> list[tuple[str, dict]]:
    """(name, pod spec) for every workload in k8s/*.yaml."""
    pods = []
    for path in sorted(K8S.glob("*.yaml")):
        for doc in yaml.safe_load_all(path.read_text(encoding="utf-8")):
            spec = _pod_spec(doc) if doc else None
            if spec is not None:
                pods.append((f"{path.name}:{doc['kind']}/{doc['metadata']['name']}", spec))
    return pods


def _containers(pod: dict) -> list[dict]:
    """Init containers run in the same pod, with the same rights, so they count."""
    return pod.get("initContainers", []) + pod["containers"]


PODS = _pods()


def test_the_manifests_hold_workloads():
    assert PODS, f"no workload found under {K8S}"


@pytest.mark.parametrize(("name", "pod"), PODS, ids=[n for n, _ in PODS])
def test_every_container_runs_as_non_root(name, pod):
    pod_level = (pod.get("securityContext") or {}).get("runAsNonRoot")
    for container in _containers(pod):
        own = (container.get("securityContext") or {}).get("runAsNonRoot")
        assert own is True or (own is None and pod_level is True), (
            f"{name}: container {container['name']} may run as root"
        )


@pytest.mark.parametrize(("name", "pod"), PODS, ids=[n for n, _ in PODS])
def test_no_volume_is_mounted_under_root_home(name, pod):
    for container in _containers(pod):
        for mount in container.get("volumeMounts", []):
            path = mount["mountPath"]
            assert not (path == "/root" or path.startswith("/root/")), (
                f"{name}: {mount['mountPath']} is unreachable for a non-root user"
            )


def test_the_chown_upgrade_waits_checks_and_applies_the_new_manifest():
    """The README's keep-the-models upgrade must not bring the old root pod back.
    It waits for the old pod to be gone, fails the helper if a file is still not
    owned by 10001, and applies the manifest only after that succeeds: scaling the
    old Deployment back up would start Ollama as root again."""
    readme = (K8S / "README.md").read_text(encoding="utf-8")
    block = readme[readme.index("kubectl scale deploy/flood-ollama --replicas=0"):]
    block = block[:block.index("```")]
    assert "--replicas=1" not in block
    assert block.index("while kubectl get pod -l app=flood-ollama") < block.index("ollama-chown")
    assert "find /m ! -user 10001" in block
    assert "&& kubectl apply -f flood-to-policy.yaml" in block


def test_the_streamlit_pod_runs_in_hosted_mode():
    """The Streamlit page approves and drafts without a token. In a cluster every
    pod has a private address, and the README suggests an Ingress to it, so the
    pod must refuse model and write actions as the public demo does."""
    pod = dict(PODS)["flood-to-policy.yaml:Deployment/flood-app"]
    env = {e["name"]: e.get("value") for e in pod["containers"][0].get("env", [])}
    assert env.get("HOSTED") == "1"
