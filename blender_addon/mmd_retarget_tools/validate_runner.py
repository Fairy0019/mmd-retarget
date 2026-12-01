# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
"""独立 Blender 进程里的验证入口（由 add-on 调用）。"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
for candidate in (_HERE, _HERE.parents[1] / "src"):
    if (candidate / "mmd_retarget").is_dir():
        text = str(candidate)
        if text not in sys.path:
            sys.path.insert(0, text)

from mmd_retarget.validate import summarize, write_json  # noqa: E402
from mmd_retarget.validate_blender import run_validation  # noqa: E402


def main() -> int:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=None)
    ap.add_argument("--motion", default=None)
    ap.add_argument("--out", required=True)
    ap.add_argument("--json", default=None)
    ap.add_argument("--step", type=int, default=20)
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--end", type=int, default=None)
    ap.add_argument("--threshold-mm", type=float, default=2.0)
    ap.add_argument("--max-pairs", type=int, default=200)
    ap.add_argument("--no-markers", action="store_true")
    ap.add_argument("--visibility", action="store_true")
    ap.add_argument("--visibility-points", type=int, default=3)
    ap.add_argument("--camera", default=None)
    ap.add_argument("--thumbnails", default=None)
    ap.add_argument("--contact-sheet", default=None)
    ap.add_argument("--save-blend", default=None)
    ap.add_argument("--parts-config", default=None)
    args = ap.parse_args(argv)

    records = run_validation(
        model_path=args.model,
        motion_path=args.motion,
        out_csv=args.out,
        step=args.step,
        start=args.start,
        end=args.end,
        threshold_mm=args.threshold_mm,
        max_pairs=args.max_pairs,
        markers=not args.no_markers,
        visibility=args.visibility,
        camera=args.camera,
        visibility_points=args.visibility_points,
        thumbnails=args.thumbnails,
        contact_sheet=args.contact_sheet,
        save_blend=args.save_blend,
        parts_config=args.parts_config,
    )
    if args.json:
        write_json(records, args.json)
    stats = summarize(records)
    print(f"[validate] records={stats['records']} frames={stats['frames']}")
    print(f"[validate] severity={stats['by_severity']}")
    print(f"[validate] max_depth_mm={stats['max_depth_mm']:.2f}")
    print(f"[validate] written={args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
