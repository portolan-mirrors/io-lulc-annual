#!/usr/bin/env python3
"""Offline tests of tools/checksums.py with a fake S3 client.

Checks the sha256 multihash, that a short read fails, that unchanged entries
are reused without a read, and that a same-size object with a new ETag is
hashed again.

Run: .venv/bin/python tests/test_checksums.py   (needs pyarrow and boto3)
"""
from __future__ import annotations

import hashlib
import io
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

import pyarrow as pa  # noqa: E402
import pyarrow.parquet as pq  # noqa: E402

import checksums  # noqa: E402

failures = []


def check(cond, msg):
    if not cond:
        failures.append(msg)
        print(f"FAIL  {msg}")


class FakeS3:
    def __init__(self, blobs):
        self.blobs, self.reads = blobs, []

    def get_object(self, Bucket, Key, IfMatch):
        self.reads.append(Key)
        return {"Body": io.BytesIO(self.blobs[Key])}


def listing(path, rows):
    pq.write_table(pa.Table.from_pylist(
        [{"key": k, "size": s, "etag": e, "last_modified": "2026-01-01T00:00:00Z"} for k, s, e in rows]), path)


def table(path):
    return {r["key"]: r for r in pq.read_table(path).to_pylist()}


blobs = {"18T_2024.tif": b"a" * 10, "37M_2024.tif": b"b" * 20}
want = {k: "1220" + hashlib.sha256(v).hexdigest() for k, v in blobs.items()}
with tempfile.TemporaryDirectory() as d:
    tmp = Path(d)
    lst, out = tmp / "listing.parquet", tmp / "checksums.parquet"
    listing(lst, [("18T_2024.tif", 10, "e1"), ("37M_2024.tif", 20, "e2"), ("index.ndjson", 3, "e3")])
    fake = FakeS3(blobs)
    checksums.client = lambda: fake
    check(checksums.main([str(lst), str(out), "--workers", "2"]) == 0, "first run succeeds")
    got = table(out)
    check({k: v["checksum"] for k, v in got.items()} == want, f"multihashes: {got}")
    check(sorted(fake.reads) == sorted(blobs), "only the COGs are read")

    fake.reads.clear()
    checksums.main([str(lst), str(out)])
    check(fake.reads == [], "an unchanged listing reads nothing")

    blobs["18T_2024.tif"] = b"c" * 10
    listing(lst, [("18T_2024.tif", 10, "e9"), ("37M_2024.tif", 20, "e2")])
    checksums.main([str(lst), str(out)])
    check(fake.reads == ["18T_2024.tif"], f"a new ETag of the same size is re-hashed: {fake.reads}")
    check(table(out)["18T_2024.tif"]["checksum"] == "1220" + hashlib.sha256(b"c" * 10).hexdigest(),
          "the new checksum replaces the old")

    listing(lst, [("18T_2024.tif", 11, "e10"), ("37M_2024.tif", 20, "e2")])
    try:
        checksums.main([str(lst), str(out)])
        check(False, "a short read must fail")
    except SystemExit as exc:
        check("read 10 bytes" in str(exc), f"short read message: {exc}")

if failures:
    raise SystemExit(f"{len(failures)} failure(s)")
print("OK: checksums tests passed")
