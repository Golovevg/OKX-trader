# AUD-O10 — OS security remediation and residual applicability

Observed 2026-12-11, exact revision 02195f4cf70a9ccd60c4d91d27322c9484800e89, scan [48800591963](https://github.com/Golovevg/OKX-trader/actions/runs/48800591963): 271 HIGH/CRITICAL package-image occurrences per architecture, 28 distinct CVEs on AMD64. No statement of exploitation. Baseline results preserved. Python/Engine/UI each 56 (9 fixable, 47 without reported fix); Node 25 (16/9); PostgreSQL 78 (12/66).

## Remediation
- All available HIGH/CRITICAL package fixes reported by Trivy pinned in docker/security/{python,node,postgres}.txt: 6, 16, 9 exact package versions, respectively. Build fails if unavailable; APT repository remains mutable, so snapshot/dpkg manifests and repeat build evidence remain required.
- Patched Python runtime and Node build stage; patched PostgreSQL test service is now actually used by crash tests. No production database migration.
- Raw upstream images remain scanned as comparison evidence. The strict zero HIGH/CRITICAL gate applies to effective Engine, UI, Node build stage and PostgreSQL test image; no vulnerability exclusions or ignore-unfixed flag. This scopes the gate to what is actually used, rather than counting a replaced upstream package twice. Unfixed serious findings in effective images still block acceptance.
- Alternative official images are scanned at resolved digests on both native architectures; compatibility probes are diagnostic only. Alpine uses musl and cannot be accepted with existing glibc-only wheel hashes unless separately qualified. PostgreSQL --version alone is not compatibility acceptance; actual crash tests must follow any switch.
- Removal simulation only. Do not remove essential packages, shared libraries or dependencies of Python/Node/Postgres based on package names. Require dependency graph, linkage, runtime and repeat security evidence.

## Preliminary applicability (not a VEX waiver)
| CVE/group | Exposure in this system | Required evidence |
|---|---|---|
| CVE-2023-45853 | MiniZip, not all zlib functionality; Debian tracker notes contrib/minizip is not built/provided for some zlib binaries. Node is build-stage only, but build supply chain still matters. | Verify actual binary package contents, installed MiniZip and symbols/linked code; compare vendor status; no exclusion pending evidence. https://security-tracker.debian.org/tracker/CVE-2023-45853 |
| CVE-2026-6653, 74860, 86138, 86140, 86142, 86143, 86144 | libxml2 in PostgreSQL test image; XML parser attack surface. No XML entry point identified in examined application paths, not proof of no reachability. | Verify linked library, SQL/XML functionality, input paths, and alternate PostgreSQL image crash tests. https://security-tracker.debian.org/tracker/CVE-2026-6653 |
| CVE-2026-119373/119374/119379 | SQLite is directly used by runtime_cache.py, runtime_history.py, equity_history.py, ui/research_jobs.py. Parameterized queries reduce injection but do not protect malformed DB/WAL files. Private temp DB and read-only mounts mitigate only some paths. | Check actual linked SQLite version and compile features, trusted path/volume permissions and corrupt DB/WAL handling. Do not remove SQLite. https://www.sqlite.org/cves.html |
| CVE-2026-76642/78408/78409/78410 | util-linux privileged operations; container UID 10001, read-only root, cap_drop ALL, no-new-privileges in compose reduce exposure. | Confirm effective capabilities, mount/nsenter/unshare binaries, dependency/essential status, no privileged configuration. https://openwall.com/lists/oss-security/2026/09/04/6 |
| CVE-2026-54369/16742/9538/2025-69720/41992/24882 | libacl, systemd/udev, Perl, ncurses, gzip, GnuPG: base-image or tooling packages, actual reachability not established. | Package and linkage inventory, simulate individual purge, verify no essential package or required dependency is removed. |
| CVE-2026-136270/107494/124709/124851/53613/2025-6020/85091 | Known available fixes included in exact package list; libc/TLS/compression are material runtime or build dependencies. | Verify installed versions and rescan; run full regression and actual PostgreSQL crash tests. |

Residual risk R-MN-03 remains open. No HIGH/CRITICAL exception, no claim of non-exploitability, no merge/live/demo. Main and frozen Bypass unchanged. 
