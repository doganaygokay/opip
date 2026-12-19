# ADR 012: OpenShift deployment layout

Status: accepted, 2026-12-18. The user asked for one container per pod. Deployment itself still
needs the user's approval.

## Context

OPIP runs as six Compose services (ADR 001, 010). For phase 8 it goes to one NONPROD OpenShift
namespace, under the restricted SCC: an arbitrary UID with group 0, no root, no added capabilities.
There is no login yet (planned for phase 8), and real metric data must not be reachable by everyone
who can reach the router.

## Decision

- **One container per pod**, one workload per Compose service: PostgreSQL as a StatefulSet, the
  backend, both workers and the frontend as Deployments, the migrations as a Job. No init containers
  and no sidecars: the backend waits for the migrations through its readiness check (schema revision),
  the Job retries until PostgreSQL answers.
- **Kustomize, no Helm**: plain manifests in `deploy/openshift/base`, an overlay per environment.
  `oc` and `kubectl` include it; nothing else to install or approve.
- **The same images as locally.** The backend image serves the API, the workers and the migrations
  with different commands. PostgreSQL is the official image; with `PGDATA` in a subfolder of the
  volume it runs under any UID.
- **Two volumes besides the database.** `opip-incoming` for files to import, `opip-work` for
  synthetic data and ground truth, mounted only by the data worker, so ground truth never sits below
  the import folder. The import folder is read only for the backend and the worker. Files are copied
  in through a pod that is scaled to zero when not used. The volumes are ReadWriteOnce, so the pods
  that share `opip-incoming` are placed on the worker's node.
- **No Route by default.** Access through `oc port-forward` until there is a login; a Route is
  prepared with a source address allowlist and stays disabled. *Changed in 0.8.0 (ADR 013): with the
  login the NONPROD overlay has the Route again.*
- **Network policies**: nothing reaches the pods except the router to the frontend, the frontend to
  the API, and the application pods to PostgreSQL.
- **Images built in the cluster** with binary Docker builds from the committed repository
  (`oc start-build --from-repo=.`), with ImageStreams that pods can name directly. A registry works
  as well through the overlay's image names.
- **Tested locally on k3s** with the restricted Pod Security profile and an arbitrary UID
  (`scripts\test-openshift.ps1`). The script uses its own kubeconfig only.

## Alternatives

- **One pod with all containers:** rejected by the user; it also restarts everything together and
  cannot spread over nodes.
- **Helm chart:** templating that the six objects do not need, and another tool.
- **Red Hat's PostgreSQL image:** made for OpenShift, but other variable names and a version that
  may differ from the local PostgreSQL 17, so backups would not move between the two.
- **Init container for the migrations:** a second container per pod, against the decision above.

## Consequences

- A Job cannot be changed: upgrades delete it first (`deploy/openshift/README.md`).
- ReadWriteOnce volumes tie the backend, the data worker and the upload pod to one node. With a
  ReadWriteMany storage class the affinity can go.
- The k3s test does not run BuildConfigs, ImageStreams, Routes or the router labels of the network
  policy. They are checked at the first deployment.

## First deployment (2026-12-18)

- Restricted SCC, the network policies, the volumes and the migration Job worked as designed; no
  change to the pods was needed.
- In-cluster builds depend on the cluster's way out: PyPI worked, npm did not, and the company Nexus
  has no npm repository. Decision: the frontend may be built outside the cluster and only packaged
  there (`scripts/build-frontend-openshift.ps1`, BuildConfig `opip-frontend-prebuilt`, same output
  image), instead of keeping a built frontend in Git or requiring Docker on the work computer.
- The first deployment used ImageStreams named `-local`; `deploy/openshift/README.md` records this and
  what to do before the next `oc apply`.
- A temporary Route without a source restriction was created for the user; OPIP has no login, so it
  must go or be restricted. A login in front of OPIP stays planned for phase 8.
