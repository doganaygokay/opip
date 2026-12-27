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
  overlays/nonprod/  the NONPROD namespace: image tags, login required, Route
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
   `opip-backend:0.8.0` and `opip-frontend:0.8.0` in the namespace.
   *Alternative:* build with `docker compose build`, push to a registry the cluster can pull from, and
   set `newName` in `overlays/nonprod/kustomization.yaml` to the full image names.
3. **Database password**, once, never in Git:
   ```sh
   oc create secret generic opip-db --from-literal=password="$(openssl rand -base64 24)"
   ```
   PowerShell: `oc create secret generic opip-db --from-literal=password=$([guid]::NewGuid().ToString('N'))`.
   PostgreSQL takes the password when the volume is first created; changing the Secret later does
   not change it.
4. **Login settings**, once, never in Git: the Secret `opip-auth` (see "Login" below). Without it
   the backend does not start: NONPROD requires a login.
5. **Application**: `oc apply -k deploy/openshift/overlays/nonprod`
6. **Wait**: `oc wait --for=condition=complete job/opip-migrate --timeout=600s`, then
   `oc get pods`. The migration job may fail a few times while PostgreSQL starts; that is expected.
   The backend is ready only once the migrations are applied.
7. **Open it**: `oc get route opip -o jsonpath='{.spec.host}'` gives the address (HTTPS). Sign in with
   a user listed in `OPIP_AUTH_ADMIN_USERS`, then set up roles under Settings > Access control.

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
3. Secrets > Create > Key/value secret: name `opip-auth`, one key per setting of "Login" below.
4. Paste `console/2-app.yaml` and create.
5. Workloads > Pods: `opip-migrate` ends as Completed (after a few failed tries while PostgreSQL starts),
   all others become Running and ready. Networking > Routes > `opip` shows the address.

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
  checked. Since 0.8.0 the overlay brings its own Route `opip` behind a login: delete `opip-temporary-access` then.
- **Measured right after start** (idle, not a load test): backend 3m CPU / 89 MiB, frontend 1m / 7 MiB,
  PostgreSQL 10m / 40 MiB, worker 7m / 70 MiB, analysis worker 2m / 70 MiB. With two weeks of one
  cluster the database held 2.3 GB (about 250 MB a day per cluster): 10 GiB is too small, expand the
  volume (the storage class allows it).

## The 0.8.0 deployment (2026-12-19)

Done by the Claude session on the work computer, with the user, in the same project as before:

- **Secret `opip-auth`** with the directory address, base DN, bind DN, the first administrator's user
  name and the service account's password (entered by the user in the console). Certificates are
  checked; no CA Secret was needed.
- **Images:** the backend built in the cluster from the 0.8.0 commit, the frontend built on the work
  computer and packaged in the cluster ("Building the frontend outside the cluster"), both tagged `0.8.0`.
  The `0.7.0` images were kept for a rollback.
- **Migration** 0005 → 0006 by the Job; the existing database volume (expanded to 50 GiB) was kept. A
  backup exists according to the user; it was not checked.
- **Route `opip`** with edge TLS. Checked: the page opens over HTTPS, the API answers 401 without a
  session, the service account binds and finds the administrator, and the user signed in.
- **First sign-in failed** with "The directory cannot be reached": the nested-group search took about 12
  seconds and the timeout was 5. `OPIP_LDAP_TIMEOUT_SECONDS: "30"` in `overlays/nonprod/config.yaml`
  fixed it; nested groups stay on. A sign-in therefore takes over 10 seconds there; setting
  `OPIP_LDAP_GROUP_BASE_DN` to the subtree that holds the OPIP groups should shorten it (not tried).
- **Not yet tested there:** roles given to groups, cluster and namespace limits, a user without a role.

## Login

Users sign in with their directory (Active Directory or LDAP) user name and password; OPIP never
stores passwords. What each user may see and do comes from roles, and roles are given to directory
groups under Settings > Access control. Decisions: `docs/adr/013-login-and-access.md`.

Everything about the directory goes into the Secret `opip-auth`, never into Git. Each key becomes an
environment variable of the backend:

| Key | Required | Value |
|---|---|---|
| `OPIP_LDAP_URL` | yes | `ldaps://<server>:636`, or `ldap://<server>:389` together with `OPIP_LDAP_START_TLS=true` |
| `OPIP_LDAP_BASE_DN` | yes | where users are searched, e.g. `DC=example,DC=com` |
| `OPIP_LDAP_BIND_DN` | yes, for AD | a service account that may search users and groups |
| `OPIP_LDAP_BIND_PASSWORD` | with the bind DN | its password |
| `OPIP_AUTH_ADMIN_USERS` | yes | a JSON list of user names that are always administrators, e.g. `["<your user>"]` |
| `OPIP_LDAP_CA_FILE` | when the server's certificate is not publicly trusted | `/etc/opip/ldap/ca.crt` (see below) |
| `OPIP_LDAP_GROUP_BASE_DN` | no | limits the groups considered to this subtree |
| `OPIP_LDAP_USER_FILTER` | no | default `(&(objectClass=user)(sAMAccountName={username}))`; for OpenLDAP e.g. `(uid={username})` |
| `OPIP_LDAP_NESTED_GROUPS` | no | `true` (default) also counts groups reached through other groups; AD only, `false` otherwise. The nonprod overlay sets `false`: the search took about 12 seconds per sign-in there |
| `OPIP_BRAND_NAME` | no | the organisation's name on the login page |
| `OPIP_BRAND_LOGO_FILE` | no | its logo, PNG, SVG or WebP up to 512 KiB, e.g. `/etc/opip/brand/logo.png` (see below) |
| `OPIP_ALLOWED_HOSTS` | no | pins the accepted host names, e.g. `["<route host>", "localhost"]` |

```sh
oc create secret generic opip-auth \
  --from-literal=OPIP_LDAP_URL='ldaps://<server>:636' \
  --from-literal=OPIP_LDAP_BASE_DN='<base DN>' \
  --from-literal=OPIP_LDAP_BIND_DN='<service account DN>' \
  --from-literal=OPIP_LDAP_BIND_PASSWORD='<password>' \
  --from-literal=OPIP_AUTH_ADMIN_USERS='["<your user>"]'
```

When the directory's certificate is signed by a company CA, put the CA certificate (PEM) into its own
Secret and point OPIP at it:

```sh
oc create secret generic opip-ldap-ca --from-file=ca.crt=<company-ca.pem>
oc set data secret/opip-auth OPIP_LDAP_CA_FILE=/etc/opip/ldap/ca.crt
```

After changing either Secret, restart the backend: `oc rollout restart deployment/opip-backend`.

**Login page.** The organisation's name and logo come from the deployment, never from Git (the
repository is public). Without them the page shows OPIP alone:

```sh
oc create configmap opip-brand --from-file=logo.png=<logo file>
oc set data secret/opip-auth OPIP_BRAND_NAME='<name>' OPIP_BRAND_LOGO_FILE=/etc/opip/brand/logo.png
oc rollout restart deployment/opip-backend
```

**Direct groups only (nonprod).** With `OPIP_LDAP_NESTED_GROUPS: "false"` a role counts only for users
who are direct members of its group. Users in `OPIP_AUTH_ADMIN_USERS` stay administrators. Check after
the change that each role names a group its users belong to directly; `memberOf` of a user lists those.

**First sign-in.** The users in `OPIP_AUTH_ADMIN_USERS` may do everything. Under Settings > Access
control, add your administrators' directory group to the built-in role *Administrator*, then create
roles for everyone else, for example:

- *Infrastructure*: every "view" permission, all clusters, nothing to run or change.
- *Application owners of team X*: view resource optimization, limited to their namespaces
  (`team-x-*`); they see only the workloads of those namespaces.

A user without a matching role can sign in but sees nothing. Sign-ins, failed attempts and every
change to roles are listed in the audit log.

**Checks.** When sign-in answers "The directory cannot be reached", `oc logs deployment/opip-backend`
shows `ldap_unavailable` (server not reachable: egress rules of the cluster, port, certificate) or
`ldap_service_bind_failed` (wrong bind DN or password). A wrong user password is a failed sign-in.

## Access

The Route `opip` gives the address over HTTPS (edge TLS, HTTP is redirected); the cluster assigns the
host name. Everything behind it requires a sign-in. To limit who may connect as well, add to the Route
the annotation `haproxy.router.openshift.io/ip_whitelist: "<addresses or CIDRs>"`.
Port forwarding (`oc port-forward service/opip-frontend 8080:8080`) still works for namespace members;
the session cookie is marked Secure, which browsers accept on http://localhost too.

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
