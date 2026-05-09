#!/usr/bin/env python3
from __future__ import annotations

import argparse
from pathlib import Path

from roslander_support_core import collect_package


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Upload RosLander collector, run it over SSH, and download the tar.gz package."
    )
    parser.add_argument("--host", required=True)
    parser.add_argument("--user", default="ubuntu")
    parser.add_argument("--password", default="ubuntu")
    parser.add_argument("--port", type=int, default=22)
    parser.add_argument("--script", required=True)
    parser.add_argument("--out-dir", required=True)
    parser.add_argument("--rootfs", default="")
    parser.add_argument("--remote-dir", default="/tmp/roslander_support_collect")
    args = parser.parse_args()

    local_pkg = collect_package(
        host=args.host,
        user=args.user,
        password=args.password,
        port=args.port,
        script=Path(args.script),
        out_dir=Path(args.out_dir),
        rootfs=args.rootfs,
        remote_dir=args.remote_dir,
    )
    print(f"downloaded: {local_pkg}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
