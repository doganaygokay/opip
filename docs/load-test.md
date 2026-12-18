# Load test report, phase 6

Measured on 2026-12-17 and 2026-12-18 on the development computer: Windows 10, Docker Desktop with 8 CPUs
and 7.7 GB of memory. All data is synthetic. The results apply to this computer only.

The test runs in its own stack (`compose.load.yaml`) with its own database, ports and folders. Repeat it with
`scripts\load-test.ps1`; `-Quick` takes about four minutes, `-Remove` deletes the stack and its data.

## Result

OPIP stays stable and usable under this load: 10 simultaneous users, 108 million measurements, and data
generation at the same time. No request failed except during a database restart that was part of the test.
One request is slower than the limit of 2 seconds on the largest cluster: the suggestions for unusual days.

## Generating and importing

| Dataset | Clusters | Days | Measurements | Seconds | Per second |
|---|---|---|---|---|---|
| Short | 1 | 14 | 231,869 | 15 | 15,400 |
| Broken: gaps, duplicates, invalid lines | 2 | 28 | 894,231 | 45 to 51 | 17,700 to 19,700 |
| Large: 100 nodes, 500 deployments | 1 | 28 | 6,416,223 | 486 | 13,200 |
| Large, into a database that holds 108 million | 1 | 14 | 3,180,998 | 225 | 14,100 |
| Before the importer was changed: fleet | 10 | 60 | 10,092,573 | 1,367 | 7,400 |

- The speed does not fall as the tables grow. One day of the large cluster is about 230,000 measurements and
  takes about 16 seconds.
- The year of two clusters (12,651,375 measurements) was interrupted on purpose, so it has no total time.
  Its batches were written at 15,000 to 19,000 per second from the first month to the last.

## Several users

Ten users read all pages, with half a second between requests on average.

| Situation | Requests | Errors | Slowest P95 apart from unusual days | Unusual days, median / P95 |
|---|---|---|---|---|
| Before the changes, while data was generated | not kept | not kept | below 0.7 s | 5.1 s / 7.6 s |
| After, while a year was generated | 1,078 | 0 | 0.55 s | 0.24 s / 1.4 s |
| After, 108 million measurements | 700 | 0 | 0.95 s | 0.27 s / **3.9 s** |
| `-Quick`, while data was generated | 1,246 | 0 | 0.09 s | 0.04 s / 0.10 s |

## Largest database

108 million measurements, 9.4 GB. The large cluster has 364 days; 336 of them were copied inside the database
from the generated 28 days to save time.

| Action | Seconds |
|---|---|
| 364 days of a cluster | 0.18 to 0.44 |
| 364 days of a node | 0.03 to 0.06 |
| List of 100 nodes | 0.03 to 0.46 |
| Usage of a container | 0.04 |
| Unusual days, one user | 0.6 |
| Forecast | 7.7 |
| Recommendations for 500 deployments | 16.2 |
| Model test | 75.8 |
| Delete the oldest 30 days of one cluster (4.3 million workload measurements) | 7.2 |
| Delete a whole dataset (84 million) | 292; pages answered within 0.5 |

Deleted space is reused by PostgreSQL, but not returned to the disk.

**Partitions are not needed yet.** Reading, importing and deleting are all fast enough without them. See ADR 010.

## Interruptions

While the year was generated:

| Interruption | What happened |
|---|---|
| PostgreSQL restarted | The API answered 503 for about a second, then normally. The job was repeated |
| Worker killed (`kill -9`) | The job continued on its third attempt and skipped the finished batches |

Afterwards 12,651,375 measurements were stored, exactly as many as were written, without duplicates.

In the broken dataset every line was accounted for: 338,475 read = 321,951 imported + 9,788 duplicate + 6,736
invalid, and 327,705 = 311,749 + 9,340 + 6,616. A batch with a missing file was rejected and the others imported.

## Backup and restore

| Step | Result |
|---|---|
| Backup of 30.7 million measurements | 32 s, 151 MB |
| Restore | 279 s. Row counts and key hashes of all tables, and the values of one cluster (2,974,872), were identical |
| Damaged file | Refused, data untouched |
| Backup of a newer OPIP version | The start failed and OPIP returned to the previous data by itself |

## Found and fixed

| Problem | Change |
|---|---|
| A forecast waited until a long generation had finished | Analyses run in a worker of their own |
| Importing spent most of its time looking for duplicates | Duplicates are removed before inserting; about twice as fast |
| Unusual days took 5 seconds with several users | Cheaper calculation that reads only the metrics it needs |
| An interrupted database connection ended a job as failed | The job is repeated |
| Data deleted during an analysis caused an unexpected error | Analyses read one snapshot and explain the problem |
| Prediction intervals contained too few measurements | They are widened from tests on past data (`STATISTICAL_MODELS.md`) |
| Numerical libraries used more threads than helped | One thread; model tests take 35 to 40% less time |

## Limits of this test

- All users came from the same computer, through the API and not through browsers.
- Real clusters may have other numbers of containers, gaps and file sizes.
- The database was not larger than 10 GB and nothing ran for longer than a few hours.
