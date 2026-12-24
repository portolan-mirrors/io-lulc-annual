"""List the public io-10m-annual-lulc bucket into a Parquet table.

One anonymous ListObjectsV2 walk (about 6,700 objects, 7 pages). The table
(key, size, etag, last_modified) is the sync's change signal and the input to
tools/checksums.py and tools/build_items.py.

Usage: python tools/listing.py OUT.parquet
"""

from __future__ import annotations

import sys
from pathlib import Path

import boto3
import pyarrow as pa
import pyarrow.parquet as pq
from botocore import UNSIGNED
from botocore.config import Config

BUCKET = "io-10m-annual-lulc"

SCHEMA = pa.schema([("key", pa.string()), ("size", pa.int64()),
                    ("etag", pa.string()), ("last_modified", pa.string())])


def list_bucket() -> list[dict]:
    s3 = boto3.client("s3", region_name="us-west-2",
                      config=Config(signature_version=UNSIGNED))
    rows = []
    for page in s3.get_paginator("list_objects_v2").paginate(Bucket=BUCKET):
        for o in page.get("Contents", []):
            rows.append({"key": o["Key"], "size": o["Size"],
                         "etag": o["ETag"].strip('"'),
                         "last_modified": o["LastModified"].strftime("%Y-%m-%dT%H:%M:%SZ")})
    return sorted(rows, key=lambda r: r["key"])


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    rows = list_bucket()
    out = Path(argv[0])
    out.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.Table.from_pylist(rows, schema=SCHEMA), argv[0])
    print(f"{len(rows)} objects, {sum(r['size'] for r in rows) / 1e9:.1f} GB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
