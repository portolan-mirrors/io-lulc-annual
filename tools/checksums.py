"""Compute file:checksum (sha256 multihash) for the upstream COGs.

The bucket's ETags are multipart for most objects, so they are not MD5s of
the bytes. This script streams each COG once from the public bucket and hashes
it. It reads a listing (tools/listing.py output) and an existing checksum
table, and hashes only objects whose ETag or size is new, so a sync after a
new release hashes only the new year.

Usage: python tools/checksums.py LISTING.parquet CHECKSUMS.parquet [--workers 16]
CHECKSUMS.parquet is read if present and rewritten in place.
"""

from __future__ import annotations

import argparse
import concurrent.futures as cf
import hashlib
import os
import sys
import time

import boto3
import pyarrow as pa
import pyarrow.parquet as pq
from botocore import UNSIGNED
from botocore.config import Config

BUCKET = "io-10m-annual-lulc"
CHUNK = 8 * 1024 * 1024


def client():
    return boto3.client(
        "s3",
        region_name="us-west-2",
        config=Config(signature_version=UNSIGNED, max_pool_connections=64,
                      retries={"max_attempts": 10, "mode": "adaptive"}),
    )


def hash_object(s3, key: str, etag: str) -> tuple[str, str, int]:
    """Stream KEY, check its ETag did not change mid-read, return its sha256."""
    resp = s3.get_object(Bucket=BUCKET, Key=key, IfMatch=etag)
    h = hashlib.sha256()
    n = 0
    body = resp["Body"]
    while True:
        buf = body.read(CHUNK)
        if not buf:
            break
        h.update(buf)
        n += len(buf)
    return key, "1220" + h.hexdigest(), n


def load_table(path: str) -> dict[str, dict]:
    if not os.path.exists(path):
        return {}
    return {r["key"]: r for r in pq.read_table(path).to_pylist()}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("listing")
    ap.add_argument("checksums")
    ap.add_argument("--workers", type=int, default=16)
    args = ap.parse_args(argv)

    listing = [r for r in pq.read_table(args.listing).to_pylist() if r["key"].endswith(".tif")]
    known = load_table(args.checksums)
    todo = [r for r in listing
            if not (r["key"] in known and known[r["key"]]["etag"] == r["etag"]
                    and known[r["key"]]["size"] == r["size"])]
    print(f"{len(listing)} COGs listed, {len(todo)} to hash "
          f"({sum(r['size'] for r in todo) / 1e9:.1f} GB)", flush=True)

    keep = {r["key"] for r in listing}
    out = {k: v for k, v in known.items() if k in keep}
    s3 = client()
    t0 = time.time()
    done_bytes = 0
    with cf.ThreadPoolExecutor(args.workers) as ex:
        futs = {ex.submit(hash_object, s3, r["key"], r["etag"]): r for r in todo}
        for i, fut in enumerate(cf.as_completed(futs), 1):
            r = futs[fut]
            key, checksum, n = fut.result()
            if n != r["size"]:
                raise SystemExit(f"{key}: read {n} bytes, listing says {r['size']}")
            out[key] = {"key": key, "etag": r["etag"], "size": r["size"], "checksum": checksum}
            done_bytes += n
            if i % 200 == 0 or i == len(todo):
                rate = done_bytes / max(time.time() - t0, 1e-9) / 1e6
                print(f"  {i}/{len(todo)} hashed, {rate:.0f} MB/s", flush=True)
                if i % 1000 == 0:
                    _write(out, args.checksums)
    _write(out, args.checksums)
    missing = keep - set(out)
    if missing:
        print(f"missing checksums: {sorted(missing)[:5]}", file=sys.stderr)
        return 1
    return 0


def _write(rows: dict[str, dict], path: str) -> None:
    table = pa.Table.from_pylist(
        sorted(rows.values(), key=lambda r: r["key"]),
        schema=pa.schema([("key", pa.string()), ("etag", pa.string()),
                          ("size", pa.int64()), ("checksum", pa.string())]),
    )
    tmp = path + ".tmp"
    pq.write_table(table, tmp)
    os.replace(tmp, path)


if __name__ == "__main__":
    sys.exit(main())
