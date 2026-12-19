# ADR 013: Login and access control

Status: accepted, 2026-12-19. The user asked for it ahead of phase 8, so that OPIP on OpenShift can
have a Route: a direct directory (LDAP/AD) login, directory groups mapped to roles, and a screen to
build roles from permissions, including roles that see only some applications.

## Context

OPIP shows real cluster data. Until now there was no login: access was limited by port forwarding
and a temporary Route. Users have company directory accounts (Active Directory), and the company
manages who belongs to which team through directory groups. Some users (application owners) should
see only the workloads of their own namespaces; others (infrastructure) everything, but change
nothing.

## Decision

- **Login in OPIP itself against the directory** (LDAP or LDAPS, StartTLS possible), with the
  `ldap3` library. A service account searches the user, the user's groups are read from `memberOf`
  and, for AD, through the in-chain rule (groups reached through other groups); then the user's own
  password is checked with a bind. OPIP stores no passwords. Directory settings and secrets come from
  environment variables, on OpenShift from the Secret `opip-auth`.
- **Sessions on the server.** A random token in an HttpOnly, SameSite=Strict, Secure cookie; the
  database keeps only its SHA-256 hash. Sessions end after 12 hours, or after 2 hours without use;
  an administrator can end a user's sessions. Groups are read at each sign-in, so a directory change
  applies at the next sign-in.
- **Login is required outside local and test.** `OPIP_AUTH_MODE=none` (everyone may do everything)
  remains for the local Docker setup and the tests; the API refuses to start with it in nonprod and
  prod.
- **Roles from permissions.** Fourteen permissions in areas (capacity, forecasts, models,
  optimization, events, data, clusters, synthetic data, access); "run", "edit" and "manage" include
  the matching "view". A role has permissions, a cluster scope (all or a list) and optionally a
  namespace scope (names or patterns with `*`). Roles are given to directory groups by group name
  (the CN, case ignored). A user holds the union of the roles of their groups. A role limited to
  namespaces may only view resource optimization: forecasts, capacity and data quality are cluster
  wide and would show other teams' figures.
- **Scope enforced on the server, in one place for clusters.** Every route declares its permission;
  a unit test fails when a route has none. The permission's scope is applied to every ORM query that
  touches clusters (a query option on the session), and checked explicitly where a row is read by id.
  Namespace scope filters the recommendation queries; cluster totals are hidden from users limited to
  namespaces.
- **Bootstrap administrators by user name** (`OPIP_AUTH_ADMIN_USERS`, in the Secret), so the first
  administrator can sign in before any role exists and access cannot be locked out. A built-in role
  *Administrator* holds every permission; only its groups can change.
- **Audit log** in the database: sign-ins, failed sign-ins, sign-outs, role changes, ended sessions.
- **Failed sign-ins are limited per user name** (5 in 15 minutes by default), in memory. Per address
  would not work behind the router and nginx.
- **The Route is part of the NONPROD overlay** again, with edge TLS; the allowed host names accept
  any host, because the cluster assigns the Route host and it is not kept in Git.

## Alternatives

- **OpenShift OAuth proxy in front of OPIP.** No application code and no directory secrets, but it
  gives only "may enter or not": no roles, no namespace scope, and it depends on how the cluster's
  OAuth is set up. Rejected by the user in favour of the direct login.
- **An identity provider (Keycloak) with OIDC.** The cleanest for many applications, but a new
  service to run and administer for one application. Possible later; the permission and role model
  would stay.
- **Roles by user instead of by group.** Does not scale through the company; groups are already
  maintained in the directory.
- **Namespace scope for every page.** Forecasts and capacity are calculated per cluster and node;
  splitting them per namespace would be a new model, not a filter.

## Consequences

- One more dependency (`ldap3`), a migration (0006) and five tables.
- Pages and buttons a user may not use are hidden; some forms inside a page are still shown to
  view-only users, and the server answers them with "You do not have permission for this".
- Tested against an in-memory directory (`ldap3` mock). Not yet tested against a real AD: the
  in-chain group query and the service account's rights are checked at the first sign-in there.
- The local Docker setup is unchanged: no login unless `OPIP_AUTH_MODE=ldap` is set.
