"""Fail CI when a pinned or installed Python package has an OSV advisory.

Only package names and versions are sent to the public OSV querybatch API.
The installed mode scans the complete image package set after dependency
resolution. Huawei SDK 3.1.220 pins PyMongo 4.18.2 and pyasn1 <=0.6.3.
Its ``bson.decode`` input is the ``bytes`` value ``response.content``;
the PyMongo advisory concerns mmap/array-like buffers. The application uses
Huawei's outbound signer and does not call its ASN.1 signature verifier on
untrusted input. These version-specific waivers must be reviewed whenever the
SDK or its call sites change and removed when the SDK unpins them.
Any other advisory or version fails.
"""

from __future__ import annotations

import json
import re
import sys
from importlib import metadata
from pathlib import Path
from urllib.request import Request, urlopen


REQUIREMENT = re.compile(r"([A-Za-z0-9_.-]+)(?:\[[^]]+\])?==([^\s#]+)")
OSV_QUERY_URL = "https://api.osv.dev/v1/querybatch"
ALLOWED_ADVISORIES = {
    ("pymongo", "4.18.2"): {"GHSA-98qm-wvgf-w4cf"},
    ("pyasn1", "0.6.3"): {
        "GHSA-2qm8-x737-gmw5",
        "GHSA-8ppf-4f7h-5ppj",
        "GHSA-9m75-vc3g-4x39",
        "GHSA-fm9c-5rcf-2q5p",
        "GHSA-hm4w-wwcw-mr6r",
        "GHSA-m4p7-r5rc-7g4j",
        "GHSA-mm57-4v3p-rchx",
        "PYSEC-2026-3455",
        "PYSEC-2026-3456",
        "PYSEC-2026-3457",
    },
}


def main() -> int:
    if sys.argv[1:] == ["--installed"]:
        requirements = sorted(
            (dist.metadata["Name"], dist.version)
            for dist in metadata.distributions()
            if dist.metadata.get("Name")
        )
    elif not sys.argv[1:]:
        requirements_path = Path(__file__).resolve().parents[1] / "requirements.txt"
        requirements = []
        for raw_line in requirements_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            match = REQUIREMENT.fullmatch(line)
            if match is None:
                print(f"Unpinned or unsupported requirement: {line}", file=sys.stderr)
                return 2
            requirements.append(match.groups())
    else:
        print("Usage: check_dependency_advisories.py [--installed]", file=sys.stderr)
        return 2

    if not requirements:
        print("No pinned requirements found", file=sys.stderr)
        return 2

    payload = {
        "queries": [
            {"package": {"name": name, "ecosystem": "PyPI"}, "version": version}
            for name, version in requirements
        ]
    }
    request = Request(
        OSV_QUERY_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urlopen(request, timeout=45) as response:
            results = json.load(response)["results"]
    except (OSError, ValueError, KeyError) as exc:
        print(f"OSV advisory query failed: {exc}", file=sys.stderr)
        return 2

    if len(results) != len(requirements):
        print("OSV returned an incomplete result set", file=sys.stderr)
        return 2

    affected = [
        (name, version, {item["id"] for item in result.get("vulns", [])})
        for (name, version), result in zip(requirements, results)
        if result.get("vulns")
    ]
    blocking = []
    for name, version, advisory_ids in affected:
        allowed = ALLOWED_ADVISORIES.get((name.lower(), version), set()) if sys.argv[1:] else set()
        waived = advisory_ids & allowed
        remaining = advisory_ids - allowed
        if waived:
            reason = (
                "Huawei SDK bytes-only BSON path" if name.lower() == "pymongo"
                else "Huawei SDK outbound signing; no untrusted ASN.1 decode"
            )
            print(f"WAIVED {name}=={version}: {', '.join(sorted(waived))} ({reason})")
        if remaining:
            print(f"BLOCKED {name}=={version}: {', '.join(sorted(remaining))}")
            blocking.append((name, version))
    print(f"Checked {len(requirements)} Python packages; {len(blocking)} blocked")
    return 1 if blocking else 0


if __name__ == "__main__":
    raise SystemExit(main())
