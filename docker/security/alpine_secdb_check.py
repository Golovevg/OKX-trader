"""Independent Alpine vendor secfixes check of effective image package inventories.

The vendor database lists known fixed versions, not every unresolved CVE.
A zero result therefore does not certify absence of unknown or unfixed CVEs.
"""
import hashlib
import json
import re
import subprocess
import sys
import urllib.request
from pathlib import Path


def run(image, platform, *args, data=None):
    return subprocess.run(
        ["docker", "run", "--rm", "-i", "--network", "none", "--platform",
         platform, "--entrypoint", "sh", image, "-ec", *args],
        input=data, text=True, capture_output=True, check=True,
    ).stdout


def inventory(raw):
    result = []
    for record in raw.strip().split("\n\n"):
        fields = dict(line.split(":", 1) for line in record.splitlines()
                      if re.match(r"^[PVo]:", line))
        if "P" in fields and "V" in fields:
            result.append((fields["P"], fields["V"], fields.get("o", fields["P"])))
    if not result:
        raise ValueError("empty installed APK inventory")
    return result


def feed(branch, repo, root):
    url = f"https://secdb.alpinelinux.org/{branch}/{repo}.json"
    with urllib.request.urlopen(url, timeout=60) as response:
        raw = response.read()
        print("ALPINE_VENDOR_FEED", branch, repo, response.headers.get("Last-Modified"),
              hashlib.sha256(raw).hexdigest())
    (root / f"secdb-{branch}-{repo}.json").write_bytes(raw)
    db = json.loads(raw)
    entries = db["packages"]
    if not isinstance(entries, list) or not entries:
        raise ValueError("empty vendor feed")
    records = {}
    for entry in entries:
        pkg = entry["pkg"]
        fixes = pkg["secfixes"]
        if not isinstance(fixes, dict):
            raise ValueError("invalid secfixes")
        for version, ids in fixes.items():
            if version == "0":
                continue
            if not isinstance(ids, list):
                raise ValueError("invalid advisory IDs")
            records.setdefault(pkg["name"], []).append((version, ids))
    if not records or not any(ids for fixes in records.values() for _, ids in fixes):
        raise ValueError("missing advisory data")
    print("ALPINE_VENDOR_COVERAGE", branch, repo, len(records))
    return records


def main():
    root, platform = Path(sys.argv[1]), sys.argv[2]
    all_reports = []
    images = {"engine": "okx-engine:os-audit", "ui": "okx-ui:os-audit",
              "node": "okx-node:os-audit", "postgres": "okx-postgres:os-audit"}
    cache = {}
    for label, image in images.items():
        release = run(image, platform, "cat /etc/alpine-release").strip()
        match = re.fullmatch(r"(\d+\.\d+)\.\d+(?:[-._a-zA-Z0-9]*)", release)
        if not match:
            raise ValueError(f"unrecognized Alpine release {release}")
        branch = "v" + match[1]
        if branch not in cache:
            combined = {}
            for repo in ("main", "community"):
                for name, fixes in feed(branch, repo, root).items():
                    combined.setdefault(name, []).extend(fixes)
            cache[branch] = combined
        records = cache[branch]
        raw = run(image, platform, "cat /lib/apk/db/installed")
        (root / f"apk-{label}.txt").write_text(raw)
        pkgs = inventory(raw)
        comparisons = []
        matched_origins = set()
        for name, version, origin in pkgs:
            if origin in records:
                matched_origins.add(origin)
            for fixed, ids in records.get(origin, []):
                if not all(re.fullmatch(r"[a-zA-Z0-9.+_~:-]+", v) for v in (version, fixed)):
                    raise ValueError("unsafe version token")
                comparisons.append((name, version, origin, fixed, ids))
        if not comparisons or not matched_origins:
            raise ValueError(f"no applicable security records for {label}")
        data = "".join(f"{r[1]} {r[3]}\n" for r in comparisons)
        outcomes = run(image, platform,
                       'while read -r installed fixed; do apk version -t "$installed" "$fixed"; done',
                       data=data).splitlines()
        if len(outcomes) != len(comparisons) or not set(outcomes) <= {"<", "=", ">"}:
            raise ValueError("incomplete APK comparisons")
        findings = [{"package": r[0], "installed": r[1], "origin": r[2],
                     "fixed": r[3], "advisories": r[4]}
                    for r, outcome in zip(comparisons, outcomes) if outcome == "<"]
        report = {"image": label, "release": release, "packages": len(pkgs),
                  "matched_origins": len(matched_origins), "comparisons": len(comparisons),
                  "potential_missing_fixes": findings}
        all_reports.append(report)
        print("ALPINE_VENDOR_RESULT", json.dumps(report, sort_keys=True))
    (root / "alpine-vendor-results.json").write_text(json.dumps(all_reports, indent=2))
    if any(r["potential_missing_fixes"] for r in all_reports):
        raise SystemExit("Alpine vendor database reports potential missing security fixes")


if __name__ == "__main__":
    main()
