#!/usr/bin/env python3
"""Check that asking for pandoc-crossref alone gives the newest pandoc it has.

One pandoc-crossref version is built against several pandocs, each build needs
exactly its own, and the solver takes the build with the highest number. So the
build numbers decide the pandoc (see recipes/pandoc-crossref/recipe.yaml), and
a wrong one quietly installs an old pandoc (#27).

This solves for pandoc-crossref with pixi, from the dev channel together with
the packages just built in OUTPUT (rattler-build's output directory, which is a
channel). It passes if the solution has the newest pandoc-crossref version and,
of the pandocs that version is built for, the newest. It needs pixi, and is for
linux-64 only: the build numbers are the same on every platform.

Usage: check-crossref-solve.py [--dev CHANNEL] OUTPUT
       (default: pandoc-forge/dev)
"""

import argparse
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from promote import SERVER, repodata, ver

SUBDIR = "linux-64"


def parse(filename):
    """(pandoc-crossref version, pandoc version), as tuples of numbers."""
    m = re.fullmatch(r"pandoc-crossref-([\d.]+)-pandoc([\d_]+)_pandoc_forge_\d+\.conda",
                     filename)
    if not m:
        sys.exit(f"unexpected pandoc-crossref file name: {filename}")
    return ver(m[1]), ver(m[2].replace("_", "."))


def solve(channels):
    """{package name: version} of an environment with pandoc-crossref."""
    with tempfile.TemporaryDirectory() as d:
        manifest = Path(d, "pixi.toml")
        # Without channel priority, the channels' builds compete as if they
        # were in one channel, as they will be after the upload
        manifest.write_text(
            '[workspace]\nname = "check"\nchannel-priority = "disabled"\n'
            f"channels = {json.dumps(channels)}\nplatforms = [\"{SUBDIR}\"]\n\n"
            '[dependencies]\npandoc-crossref = "*"\n')
        subprocess.run(["pixi", "lock", "--manifest-path", manifest], check=True)
        out = subprocess.run(["pixi", "list", "--json", "--frozen", "--no-install",
                              "--platform", SUBDIR, "--manifest-path", manifest],
                             check=True, text=True, stdout=subprocess.PIPE).stdout
    return {p["name"]: p["version"] for p in json.loads(out)}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--dev", default="pandoc-forge/dev")
    ap.add_argument("output", type=Path)
    a = ap.parse_args()

    built = {p.name for p in (a.output / SUBDIR).glob("pandoc-crossref-*.conda")}
    if not built:
        sys.exit(f"no pandoc-crossref in {a.output / SUBDIR}")
    published = repodata(a.dev, SUBDIR, {"pandoc-crossref"}).keys()
    if built <= published:
        print(f"{', '.join(sorted(built))}: already in {a.dev}, so the upload "
              "will skip it; nothing to check")
        return

    want = max(parse(f) for f in built | published)
    got = solve([a.output.resolve().as_uri(), f"{SERVER}/{a.dev}"])
    got = ver(got["pandoc-crossref"]), ver(got["pandoc"])
    text = lambda t: "pandoc-crossref {} with pandoc {}".format(
        *(".".join(map(str, v)) for v in t))
    if got != want:
        sys.exit(f"::error::Asking for pandoc-crossref gives {text(got)}, not "
                 f"{text(want)}: check the build numbers")
    print(f"Asking for pandoc-crossref gives {text(got)}, the newest")


if __name__ == "__main__":
    main()
