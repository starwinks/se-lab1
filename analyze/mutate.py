"""Create a disposable, deliberately defective copy of the baseline project."""

import argparse
import shutil
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("project", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
shutil.copytree(args.project, args.output, ignore=shutil.ignore_patterns("__pycache__"))
path = args.output / "qixing" / "domain.py"
source = path.read_text()
for original, mutant in (
    ("instant > self.deadline", "instant >= self.deadline"),
    ("self.total - self.repairs - self.occupied", "self.total - self.occupied"),
    ("return sum(price.unit_cents for price in self.prices)", "return missing_total"),
):
    assert source.count(original) == 1
    source = source.replace(original, mutant)
path.write_text(source)
