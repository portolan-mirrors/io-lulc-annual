#!/usr/bin/env python3
"""Upload the sync state: the listing and the checksum table the catalog was built from.

Writes work/listing.parquet and work/checksums.parquet to
<write_prefix>/sync/, outside the published catalog. tools/sync.py compares
the next listing with the first and reuses the second, so a sync hashes only
new and replaced COGs. Run it only after tools/publish.py --confirm
succeeded: the state must never get ahead of the published catalog, or a
change would be skipped.

Run: .venv/bin/python tools/publish_state.py [--via-proxy] --confirm
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import publish  # noqa: E402
from common import CHECKSUMS, LISTING  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--confirm", action="store_true", help="actually upload")
    parser.add_argument("--via-proxy", action="store_true",
                        help="write through data.source.coop (see publish.py)")
    args = parser.parse_args()
    config = publish.load_config()
    if args.via_proxy:
        config = publish.via_proxy(config)
    bucket, prefix = publish.split_s3_uri(config["write_prefix"])
    files = [(LISTING, f"{prefix}/sync/listing.parquet"),
             (CHECKSUMS, f"{prefix}/sync/checksums.parquet")]
    for local, key in files:
        print(f"target: s3://{bucket}/{key}")
    if not args.confirm:
        print("dry run. re-run with --confirm to upload.")
        return 0
    missing = [str(p) for p, _ in files if not p.exists()]
    if missing:
        sys.exit(f"missing {missing}; run tools/sync.py first")
    client = publish.s3_client(publish.aws_session(config), config)
    # checksums first: a listing without its checksums would make the next
    # sync skip hashing files it has no checksum for
    for local, key in reversed(files):
        client.upload_file(str(local), bucket, key,
                           ExtraArgs={"ContentType": "application/vnd.apache.parquet"})
    print("uploaded the sync state")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
