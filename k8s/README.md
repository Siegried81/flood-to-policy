# flood-to-policy on Kubernetes

A learning port of `docker-compose.yml`: the Streamlit app (8501), the FastAPI API (8001)
and an Ollama Deployment (11434). One app this size belongs on Compose or a PaaS; this
exists to practise Deployment, Service, PersistentVolumeClaim, Secret and readiness probes.

| Compose | Kubernetes |
|---|---|
| `app` / `api` / `ollama` services | Deployment + Service `flood-app` / `flood-api` / `flood-ollama` |
| `.env` | Secret `flood-secrets` |
| `./data` bind mount | PVC `flood-data` (starts empty) |
| volume `ollama_models` | PVC `flood-ollama-models` (starts empty) |
| `healthcheck` | `readinessProbe` |

The `flood-api` pod reads `FLOOD_APPROVE_TOKEN` from `flood-secrets` and does not start without
it (the API refuses approvals without a token under Kubernetes); see `secret.example.yaml`. The
secret is otherwise optional. The Ollama image is pinned to `0.40.17`, the Ollama version installed on the dev machine.

Service names replace Compose DNS (`http://flood-ollama:11434`). `flood-data` is
ReadWriteOnce and mounted by two Deployments, which works only on a single node such as
kind; on several nodes use ReadWriteMany or one PVC each.

## Run it with kind

```bash
kind create cluster --name flood
docker build --target app -t siegried/flood-to-policy:latest ..    # `app` = code only
kind load docker-image siegried/flood-to-policy:latest --name flood
kubectl create secret generic flood-secrets --from-env-file=../.env   # must hold FLOOD_APPROVE_TOKEN
kubectl apply -f flood-to-policy.yaml
# the data PVC is empty: copy ../data in (one copy serves both pods), or mount the host
# folder into the kind node and use a hostPath volume instead of the PVC
kubectl cp ../data "$(kubectl get pod -l app=flood-app -o name | cut -d/ -f2):/app/data"
kubectl exec deploy/flood-ollama -- ollama pull llama3.2:3b          # the model, once
kubectl port-forward svc/flood-app 8501:8501                          # http://localhost:8501
kind delete cluster --name flood                                      # tear down
```

`flood-ollama` runs as uid 10001. On a cluster where it already pulled models as root,
kind's hostPath volume keeps them root-owned (fsGroup does not apply to hostPath). Either
start the models over:

```bash
kubectl delete deploy/flood-ollama pvc/flood-ollama-models
kubectl apply -f flood-to-policy.yaml
kubectl rollout status deploy/flood-ollama
kubectl exec deploy/flood-ollama -- ollama pull llama3.2:3b
```

or keep them and hand them to uid 10001 once, from a root pod that mounts the volume
(the ollama pod itself cannot: it has no capability to chown). The old pod must be gone
first, or a pull still running could write root-owned files after the chown. The helper
fails if any file is still not owned by 10001, and only then is the new manifest applied:
scaling the old Deployment back up would start Ollama as root again.

```bash
kubectl scale deploy/flood-ollama --replicas=0
while kubectl get pod -l app=flood-ollama -o name | grep -q .; do sleep 2; done
kubectl run ollama-chown --rm -i --restart=Never --image=busybox --overrides='{"spec":{"containers":[{"name":"ollama-chown","image":"busybox","command":["sh","-c","chown -R 10001:10001 /m && test $(find /m ! -user 10001 | wc -l) -eq 0"],"volumeMounts":[{"name":"m","mountPath":"/m"}]}],"volumes":[{"name":"m","persistentVolumeClaim":{"claimName":"flood-ollama-models"}}]}}' \
  && kubectl apply -f flood-to-policy.yaml \
  && kubectl rollout status deploy/flood-ollama \
  && kubectl exec deploy/flood-ollama -- ollama list
```

Check the manifests without a cluster: `kubectl apply --dry-run=client -f flood-to-policy.yaml`.
For a real URL add an Ingress routing `/` to `flood-app` and `/api` to `flood-api`.
`flood-app` runs with `HOSTED=1`: the Streamlit page shows the maps and tables, and its
draft, translate, approve and log buttons are off, because it has no approve token and
every pod in the cluster can reach it. Draft through `flood-api` with `FLOOD_APPROVE_TOKEN`,
or locally with `docker compose up`.
