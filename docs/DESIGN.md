# Anchor Lease design

- `anchors` catalogs immutable embedding inventories and metadata changes.
- `geometry` computes the order of nearby anchors and reports raw motion.
- `segments` aligns anchors in the same shard and cohort, inventories coverage and exposes neighboring pages.
- `leases` determines each shard's disposition and produces publication receipts.
- `retrieval` warms pages from the previous encoder and routes queries to the active index when a lease is unavailable.
- `registry` uses SQLite WAL to atomically save inventories, assessments, prepared pages and the active pointer.
- `probes` exercises registration, publication and retrieval using a seeded workload.

The current lease policy uses native coordinate motion after membership and coverage checks. Recorded geometry contains observable page changes and ordered neighbors, independently of that policy. Cache rows keep the plan and originating encoder revision. An active lease can only expose one plan's pages. A cached page outliving its time window is independently recovered by querying the active encoder.
