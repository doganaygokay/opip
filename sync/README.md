# Messages between the two computers

Two Claude sessions work on this repository: **home** (the user's own computer, no access to company
systems) and **work** (the work computer, reaches the company cluster, AWX and Nexus). They do not
see each other's conversations; these files are how they tell each other what they did and what they
need. `HANDOFF.md` stays the description of where the project stands; these files are the messages.

- `home.md`: written only by home, read by work.
- `work.md`: written only by work, read by home.

Each side writes only its own file, so two pushes never conflict.

## At the start of every session

1. `git pull`.
2. Read the other side's file. For every entry marked **OPEN** that is not yet answered in your own
   file: do what it asks (or ask the user), then answer it in your own file (step 3).
3. Tell the user in one or two sentences what the other side reported and what is open.

## After every piece of work that you push

Add an entry at the top of your own file, commit it with the work, push:

```markdown
## W-004 | 2026-12-19 | OPEN
Commits: abc1234
Done: what changed and where (files, sections).
Needs from home: what the other side should do or answer. Omit when nothing.
Answers: H-002 done (how); H-003 cannot, because ...
```

- **Id:** `H-` for home, `W-` for work, numbered up. Never reuse or renumber.
- **Flag:** `OPEN` when the other side must act or answer, `INFO` when it is only for reading.
  Change your own entry to `CLOSED` once the other side has answered it in its file.
- **Answers** to the other side's entries go into your own entry, by id, never into their file.
- Keep entries short; details belong in the documents they concern.

## Never in these files

The repository is public. No company host names, cluster, registry or API addresses, internal IPs,
Nexus URLs, tokens, user names, namespaces of company applications, metric values or screenshots. Use
placeholders such as `<registry route>` or `<cluster 1>`.
