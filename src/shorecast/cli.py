"""Command line entry point."""
from __future__ import annotations

import argparse
import json
import sys


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="shorecast", description="Shore-fishing conditions model for one spot.")
    sub = p.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("collect", help="download every input into the raw cache")
    c.add_argument("--refresh", action="store_true", help="re-download even if cached")
    c.add_argument("--offline", action="store_true")
    c.add_argument("--history-end", default=None)

    sub.add_parser("build", help="join, derive, score, write SQLite")
    sub.add_parser("validate", help="run the validation checks")
    sub.add_parser("report", help="render REPORT.md")
    sub.add_parser("charts", help="render the charts")
    sub.add_parser("all", help="build, validate, report, charts")

    ca = sub.add_parser("catches", help="catch log (the missing validation input)")
    ca.add_argument("action", choices=["add", "summary"])
    ca.add_argument("--date", default=None)
    ca.add_argument("--start", default=None)
    ca.add_argument("--end", default=None)
    ca.add_argument("--score", type=float, default=None)
    ca.add_argument("--guild", default="")
    ca.add_argument("--species", default="")
    ca.add_argument("--count", type=int, default=0)
    ca.add_argument("--notes", default="")

    a = p.parse_args(argv)

    if a.cmd == "collect":
        from .collect import collect
        collect(offline=a.offline, history_end=a.history_end)
        return 0
    if a.cmd == "build":
        from .build import build
        build()
        return 0
    if a.cmd == "validate":
        from .validate import run
        run()
        return 0
    if a.cmd == "report":
        from .report import render
        render()
        print("wrote REPORT.md")
        return 0
    if a.cmd == "charts":
        from .charts import make_all
        for f in make_all():
            print(f)
        return 0
    if a.cmd == "all":
        from .build import build
        from .charts import make_all
        from .report import render
        from .validate import run
        build()
        run()
        render()
        make_all()
        print("done")
        return 0
    if a.cmd == "catches":
        from .catches import add, summary
        if a.action == "add":
            print(add(a.date, a.start, a.end, a.score, a.guild, a.species, a.count, a.notes))
        else:
            print(json.dumps(summary(), indent=1))
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
