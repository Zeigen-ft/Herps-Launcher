"""Run with python -m ports.conversion from the launcher root."""
import argparse
import json
from .model import convert

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source")
parser.add_argument("destination")
for key in ("geometry", "texture", "model-id", "animation"):
    parser.add_argument("--" + key, required=key != "animation")
print(json.dumps(convert(**vars(parser.parse_args())), indent=2))
