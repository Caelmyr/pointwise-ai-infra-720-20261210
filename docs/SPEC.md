# Index rollout contracts

Each operation is a POST receiving one JSON object. CLI `apply` accepts the same object from a file or stdin.

| Operation | Required keys | Behavior |
|---|---|---|
| `encoders` | `index`, `version`, `created`, `width`, `anchors` | Registers an immutable embedding edition |
| `inventory` | `index`, `key` | Reads known encoder metadata using its version as key |
| `assess` | `index`, `key`, `previous`, `target`, `at`, `shelf`, `neighbors`, `minimum`, `limit` | Compares encoders and stages cache pages |
| `publish` | `index`, `key`, `at`, `expected` | Activates the assessment against the expected active receipt or `null` |
| `query` | `index`, `anchor`, `at`, `count` | Reads one neighbor page from the live index |
| `review` | `index`, `key` | Loads the exact sealed evidence and decision |
| `cache` | `index`, `key`, `at` | Verifies prepared pages and counts pages still in time |
| `shadow` | Same as `query` | Compares the served page to a fresh candidate page at the same time |
| `audit-pages` | `index`, `key` | Regenerates approved source pages and detects missing or modified cache records |
| `compare` | `index`, `key`, `second` | Explains plan and lease changes compared to a second saved plan |
| `renewals` | `index`, `key`, `at` | Lists live, expired and rebuild dispositions |
| `shard` | `index`, `key`, `shard` | Reads per-coordinate extents in an encoder version |
| `anchors` | `index`, `key`, `anchors` | Looks up specific anchor membership |
| `history` | `index` | Returns ordered publication receipts |

An anchor supplies `id`, `shard`, `cohort`, `priority` and a finite numeric `vector`. Bounds are enforced on width, tile size and incoming requests. Times are integer seconds. Visible candidates come from the anchor's shard. A cache lease expires at its deadline. Responses show both the active encoder version and the actual page version.
