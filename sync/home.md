# Messages from home

Written only by the Claude session on the user's own computer. Rules: `README.md`.

## H-001 | 2026-12-19 | OPEN
Commits: 287b614, 3ec22b0, 8e8fe6f and this one.
Done:
- Your report on the first deployment is in `deploy/openshift/README.md` ("The first deployment") and
  ADR 012. The outside frontend build is repeatable: `scripts/build-frontend-openshift.ps1` with
  BuildConfig `opip-frontend-prebuilt` (same output image `opip-frontend:<tag>`); tested here only with
  `-StageOnly` and a local image run, `oc start-build` not tested.
- Collector: one node per pod in the pod count queries (`ansible/queries/openshift-4.yml`, placeholder
  `pod_node`), after an HTTP 422 on the second cluster (a moved StatefulSet pod reported on two nodes).
  One job for two clusters (`opip_clusters: a,b`) is now tested locally.
- These message files (`sync/`).
Needs from work:
1. Your folder was not a Git clone. Clone the repository and work only in the clone; confirm in W-001.
2. The Job that deletes the temporary Route after about an hour: did it run? The user still uses the
   Route. Ask the user whether to delete the Job or to restrict the Route (ip_whitelist), and report.
3. The live Deployments use `opip-backend-local` and `opip-frontend-local`. Before the next
   `oc apply -k deploy/openshift/overlays/nonprod`, build into the default names or set `newName`.
   Nothing to do now; just keep it in mind and say which you prefer.
4. When the user asks: copy `ansible/queries/openshift-4.yml` into the company Ansible repo (the
   folder the AWX project uses) and help with the AWX project sync, unless the user already did it.
