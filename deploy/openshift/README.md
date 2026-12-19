# OPIP on OpenShift

Manifests for one OPIP instance in one namespace. Every pod runs one container; nothing needs
cluster-admin, a privileged SCC or root. Decisions: `docs/adr/012-openshift-deployment.md`.

**Status:** tested on a local Kubernetes that applies the same restrictions
(`scripts\test-openshift.ps1`), and deployed once to a company NONPROD test cluster on 2026-12-18
("The first deployment" below records how, and what differs from these files there).

| Pod | Kind | Container | Volume |
|---|---|---|---|
| `opip-postgres-0` | StatefulSet | PostgreSQL 17 | `data-opip-postgres-0` (10 GiB) |
| `opip-migrate-…` | Job, runs once | `alembic upgrade head` | none |
| `opip-backend-…` | Deployment | API (port 8000) | `opip-incoming`, read only |
| `opip-worker-…` | Deployment | imports, synthetic data | `opip-incoming` read only, `opip-work` |
| `opip-analysis-worker-…` | Deployment | forecasts, model tests, recommendations | none |
| `opip-frontend-…` | Deployment | nginx with the interface (port 8080) | none |
| `opip-upload-…` | Deployment, 0 replicas | `sleep`, to copy files in | `opip-incoming` |

```text
deploy/openshift/
  base/              everything above, plus ConfigMap, volumes and network policies
  build/             ImageStreams and BuildConfigs to build the images inside OpenShift
  overlays/nonprod/  the NONPROD namespace: image tags, host names, Route (off)
  overlays/local/    only for scripts\test-openshift.ps1
```

## What it needs

- A namespace (project) with your user as admin of it. Quota for about 1 CPU and 2 GiB memory
  requested (limits up to about 4.8 CPU and 5.8 GiB), plus up to 2 CPU and 3 GiB for an image build, and 20 GiB
  of storage in three ReadWriteOnce volumes of the default storage class.
- The `oc` client, logged in to the right cluster: check with `oc whoami --show-server` and
  `oc project` before every step.
- For in-cluster builds: Docker strategy builds allowed, and access from the build pods to
  docker.io, ghcr.io, PyPI and the npm registry (or a mirror). Otherwise build elsewhere and use a
  registry (step 2, alternative).

## Deploying

From the repository root, on the commit to deploy.

1. **Project**: `oc new-project opip-nonprod` (or `oc project <existing>`).
2. **Images**:
   ```sh
   oc apply -k deploy/openshift/build
   oc start-build opip-backend --from-repo=. --follow
   oc start-build opip-frontend --from-repo=. --follow
   ```
   `--from-repo=.` sends the committed files only, so commit first. The images become
   `opip-backend:0.7.0` and `opip-frontend:0.7.0` in the namespace.
   *Alternative:* build with `docker compose build`, push to a registry the cluster can pull from, and
   set `newName` in `overlays/nonprod/kustomization.yaml` to the full image names.
3. **Database password**, once, never in Git:
   ```sh
   oc create secret generic opip-db --from-literal=password="$(openssl rand -base64 24)"
   ```
   PowerShell: `oc create secret generic opip-db --from-literal=password=$([guid]::NewGuid().ToString('N'))`.
   PostgreSQL takes the password when the volume is first created; changing the Secret later does
   not change it.
4. **Application**: `oc apply -k deploy/openshift/overlays/nonprod`
5. **Wait**: `oc wait --for=condition=complete job/opip-migrate --timeout=600s`, then
   `oc get pods`. The migration job may fail a few times while PostgreSQL starts; that is expected.
   The backend is ready only once the migrations are applied.
6. **Open it**: `oc port-forward service/opip-frontend 8080:8080`, then http://localhost:8080.

## Deploying from the web console

Without the `oc` client, everything goes through **Import YAML** (the "+" at the top right of the
console), in the project you want:

1. Paste `console/1-build.yaml` and create. Under Builds > BuildConfigs, start `opip-backend` and
   `opip-frontend` (Actions > Start build) and wait until both are Complete. They build from
   `main` of the public GitHub repository; a private repository needs a source secret.
   If the frontend build cannot download npm packages, see "Building the frontend outside the cluster".
   When the cluster cannot reach registry.npmjs.org reliably, give the frontend build a mirror: in the
   YAML of BuildConfig `opip-frontend`, under `dockerStrategy`, add
   `buildArgs: [{name: NPM_REGISTRY, value: <URL of the npm proxy repository>}]`. Keep company
   addresses out of Git.
2. Secrets > Create > Key/value secret: name `opip-db`, key `password`, a long random value.
3. Paste `console/2-app.yaml` and create.
4. Workloads > Pods: `opip-migrate` ends as Completed (after a few failed tries while PostgreSQL starts),
   all others become Running and ready.

`console/2-app.yaml` is generated from `overlays/nonprod`; regenerate it after every change there or in
`base/` (`kubectl kustomize deploy/openshift/overlays/nonprod`).

## Building the frontend outside the cluster

When build pods cannot download npm packages (ETIMEDOUT, no npm mirror), build the interface on a
computer that can, and let OpenShift only package it:

```powershell
oc apply -k deploy/openshift/build        # adds BuildConfig opip-frontend-prebuilt
powershell -ExecutionPolicy Bypass -File scripts\build-frontend-openshift.ps1
oc rollout restart deployment/opip-frontend
```

The script runs `npm ci` and `npm run build` in `frontend/` (Node.js 24), prepares a folder with
`build/frontend-prebuilt.Dockerfile`, `nginx/` and `dist/`, shows the cluster and project and asks
before `oc start-build opip-frontend-prebuilt --from-dir=<folder> --follow`. The result is the same
`opip-frontend:<tag>` as the normal build, so the overlay needs no change. No Docker is needed on the
computer; the build pod pulls only the nginx image. `-StageOnly` stops before anything goes to a
cluster.

## The first deployment (2026-12-18)

Done by the Claude session on the work computer, with the user, in a project of a company NONPROD
cluster. What differs from these files there:

- **Images:** the backend built in the cluster from GitHub (`console/1-build.yaml`); the frontend build
  failed on npm. Both images were then built from local folders with separate binary BuildConfigs
  (`oc start-build ... --from-dir`): the frontend from a local `npm run build` packaged with a
  runtime-only Dockerfile, which is what "Building the frontend outside the cluster" now does. They are
  in the ImageStreams **`opip-backend-local:0.7.0`** and **`opip-frontend-local:0.7.0`**, and the live
  Deployments use those names. Before applying `overlays/nonprod` there again, either build into
  `opip-backend` and `opip-frontend` (the default names) or set `newName` in the overlay to the
  `-local` names; otherwise the frontend points at an image that was never built.
- **Application:** applied with `oc apply` from the `overlays/nonprod` output with the image names
  changed, after a server-side dry run; not through `console/2-app.yaml`. Secret `opip-db` holds a
  random password. No ResourceQuota in the project; the three volumes bound (20 GiB).
- **Seen while starting:** the first `opip-migrate` pod failed before PostgreSQL was ready and the Job
  retried and completed; the backend was not ready until the migration ran. Both expected.
- **Route:** `oc create route edge opip-temporary-access --service=opip-frontend --port=http
  --insecure-policy=Redirect`, without `ip_whitelist` (the user's choice), with the Route host added to
  `OPIP_ALLOWED_HOSTS` (a wrongly formatted list stopped the new backend pod until fixed; the value is
  a JSON list). A Job was created there to delete the Route after about an hour; whether it did was not
  checked. OPIP has no login, so remove the Route or restrict it (see "Access").
- **Measured right after start** (idle, not a load test): backend 3m CPU / 89 MiB, frontend 1m / 7 MiB,
  PostgreSQL 10m / 40 MiB, worker 7m / 70 MiB, analysis worker 2m / 70 MiB. With two weeks of one
  cluster the database held 2.3 GB (about 250 MB a day per cluster): 10 GiB is too small, expand the
  volume (the storage class allows it).

## Access

There is no Route by default. OPIP has no login yet, and a Route would show the data to everyone who
reaches the router. Port forwarding needs `oc` access to the namespace, so only its members get in.

When access has to be wider, enable `route.yaml` in `overlays/nonprod/kustomization.yaml` only with:
- the allowed source addresses in its `ip_whitelist` annotation, and
- the Route host added to `OPIP_ALLOWED_HOSTS` in `overlays/nonprod/config.yaml`.

A login in front of OPIP (for example the OpenShift OAuth proxy as its own pod) is planned for phase 8.

## Metric files

The import folder is the volume `opip-incoming`, mounted at `/data/incoming`. In OPIP, a cluster's
folder is `/data/incoming/<cluster_id>`.

Copy files in through the upload pod:
```sh
oc scale deployment/opip-upload --replicas=1
oc rollout status deployment/opip-upload
oc rsync data/incoming/nonprod-01/ $(oc get pod -l app.kubernetes.io/name=opip-upload -o name | cut -d/ -f2):/data/incoming/nonprod-01/
oc scale deployment/opip-upload --replicas=0
```
Copying again adds only new files, and OPIP imports only batches it has not seen.

**Shared folder:** if `/mnt/opip` is an NFS export, the cluster administrator can create a
PersistentVolume for it; then `opip-incoming` binds to that volume (`volumeName`) and AWX output
arrives without copying. This needs the export details and approval.

## Upgrading and rolling back

1. Build the new images with a new tag (the `name` of the output in `build/images.yaml`), set the tag
   in `overlays/nonprod/kustomization.yaml`.
2. `oc delete job opip-migrate --ignore-not-found` (a finished job is removed after an hour anyway;
   a Job cannot be changed in place).
3. `oc apply -k deploy/openshift/overlays/nonprod`

Back up before every upgrade that brings a migration (written in the pod, then copied, so no shell
alters the binary file):
```sh
oc exec opip-postgres-0 -- sh -c 'pg_dump -Fc -U "$POSTGRES_USER" -f /tmp/opip.dump "$POSTGRES_DB"'
oc cp opip-postgres-0:/tmp/opip.dump opip.dump
```

Rolling back means setting the old tag again. If the new version migrated the database, the old
version will not be ready (its readiness check compares the schema). Then restore the backup with
`pg_restore --clean` into the database, as `scripts/restore.ps1` does locally.

## Removing

`oc delete -k deploy/openshift/overlays/nonprod` keeps the database volume (it belongs to the
StatefulSet). `oc delete pvc data-opip-postgres-0` deletes all data, so back up first.

## Testing locally

```powershell
powershell -ExecutionPolicy Bypass -File scripts\test-openshift.ps1
```

This runs a throwaway k3s in Docker and applies `overlays/local`. That overlay enforces the restricted
Pod Security profile and gives every pod an arbitrary UID with group 0, as OpenShift's restricted SCC
does. The script checks:
- one container per pod, and the UID;
- the interface and the API;
- synthetic data, a forecast, and an import through the upload pod;
- that the import folder is read only;
- that the network policies block other pods;
- that data survives deleted pods.

It uses only its own kubeconfig, so no other cluster is touched. The k3s container is removed at the
end; `-Keep` leaves it running.

On the local test, the highest memory use was about 120 MiB for PostgreSQL and under 100 MiB for every
other pod, with small synthetic data. The requests and limits in `base/` leave room for real data;
adjust them after watching the pods in OpenShift (`oc adm top pods`, if metrics are available).
