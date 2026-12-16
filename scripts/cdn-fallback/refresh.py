"""Regenerate file-disjoint patches from an upstream checkout's staged changes."""

import argparse
from pathlib import Path
import subprocess

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path, help="Upstream checkout with staged edits")
parser.add_argument("out", type=Path, help="New directory for the generated patches")
parser.add_argument("--add", action="append", default=[], metavar="NN=PATH",
                    help="Assign a new repository-relative file to a patch number")
args = parser.parse_args()
patches = sorted(Path(__file__).with_name("patches").glob("*.patch"))
owners = {}
for patch in patches:
    for line in patch.read_bytes().splitlines():
        if line.startswith(b"diff --git a/"):
            name = line[13:].split(b" b/", 1)[0].decode()
            if name in owners:
                parser.error(f"Multiple patches own {name}")
            owners[name] = patch.name
for entry in args.add:
    number, sep, name = entry.partition("=")
    matches = [p for p in patches if p.name.startswith(number + "-")]
    if len(matches) != 1 or not sep or not name:
        parser.error(f"Expected NN=PATH, got {entry}")
    owners[name] = matches[0].name


def git(*command):
    return subprocess.check_output(["git", "-C", args.source, *command])


git("diff", "--cached", "--check")
names = git("diff", "--cached", "--no-renames", "--name-only", "-z", "HEAD").decode().split("\0")
generated = {"rust-srec/frontend/src/routeTree.gen.ts"}
generated.update(f"rust-srec/frontend/src/locales/{locale}/messages.{ext}"
                 for locale in ("en", "zh-CN") for ext in ("po", "ts"))
changes = set(names) - generated - {""}
unassigned = changes - owners.keys()
if unassigned:
    parser.error(f"Use --add NN=PATH to assign {sorted(unassigned)}")
args.out.mkdir()
for patch in patches:
    files = sorted(f for f in changes if owners[f] == patch.name)
    if not files:
        parser.error(f"No changes for {patch.name}. Check the staged files.")
    data = git("--literal-pathspecs", "diff", "--cached", "--no-renames", "--binary",
               "--full-index", "HEAD", "--", *files)
    (args.out / patch.name).write_bytes(data)
