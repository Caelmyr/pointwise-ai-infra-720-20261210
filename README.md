# Anchor Lease

## Local Python 3.11

```sh
python3 -B -m unittest discover -s tests -v
python3 -B -m anchorlease.cli demo
python3 -B -m anchorlease.cli bench --shards 8 --count 48
python3 -B -m anchorlease.cli fuzz --trials 4
```

Anchor Lease stages a new retrieval encoder and tracks the cached anchor-neighbor pages that are safe to serve while the index warms up.

```sh
python3 -B -m anchorlease.cli --db index.sqlite apply encoders sample_data/original.json
python3 -B -m anchorlease.cli --db index.sqlite apply encoders sample_data/reframed.json
python3 -B -m anchorlease.cli --db index.sqlite apply assess sample_data/policy.json
printf '%s' '{"index":"catalog","key":"morning","at":25,"expected":null}' | python3 -B -m anchorlease.cli --db index.sqlite apply publish
python3 -B -m anchorlease.cli --db index.sqlite apply query sample_data/query.json
```

`serve` uses the same index. `GET /routes` lists operations and `GET /healthz` shows listener readiness. See [request contracts](docs/SPEC.md) and [the design](docs/DESIGN.md).

## Optional Docker Compose

```sh
docker compose up --build
```
