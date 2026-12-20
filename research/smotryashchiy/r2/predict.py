"""Feature-only prediction entry point. This process never reads labels."""
import json
import sys
from pathlib import Path
from tools.genesis_smotryashchiy import assess_io_shadow, digest

def main():
    features = json.loads(Path(sys.argv[1]).read_text())
    ids = set()
    predictions = []
    for c in features:
        if set(c) != {"case_id", "packet", "catalog"} or c["case_id"] in ids:
            raise ValueError("invalid feature package")
        ids.add(c["case_id"])
        predictions.append({"case_id": c["case_id"], "actual": assess_io_shadow(c["packet"], trusted_catalog=c["catalog"])})
    print(json.dumps({"feature_sha256_canonical":digest(features),"predictions":predictions},sort_keys=True,indent=2))
if __name__ == "__main__":
    main()
