# Batch O evidence checkpoint — 2026-12-11 17:03 MSK

Evidence revision: 28d8da0d9d8e0ba08252f7abcebe3e9050d0d9b5.
- Dependency workflow [48797956650](https://github.com/Golovevg/OKX-trader/actions/runs/48797956650): 12/12 successful. Ten Python configurations each installed twice with identical version and archive SHA-256 manifests per configuration; pip check succeeded twice; no known vulnerabilities in audited Python packages. npm ci twice, no lock mutation, three dist files byte-identical by SHA-256; npm audit zero known vulnerabilities. Image manifest collection successful.
- npm lock 71 package entries with integrity and official registry URLs; action SHAs derived from executed workflow logs. Exact Python x86-64 evidence is stored in G1_Dependency_Wheel_Evidence.json. This is evidence, not yet install-time hash enforcement.
- Prior exact revision 37965ab91f9a206f1ddd53a21b516480fda29942: all eight non-macOS regression jobs successful; macOS cancelled due to newer CI revision, not passed.
- Current revision mutation 48797956482, PostgreSQL 48797956470, profile 48797956457 successful. Offline regression 48797956695 not yet fully complete.
- New native amd64/arm64 container wheel collection uses exact pinned Python base image. No hash lock will be declared qualified until native platform evidence and hash-enforced installations pass.
- New native amd64/arm64 OS security scan uses Trivy v0.77.0 official release archives, checked against published GitHub release asset SHA-256. Scans three pinned base images and two locally built candidate images, records OS inventory and all severities, fails on HIGH/CRITICAL findings (including no-fix findings). This is a conservative proposed release gate; no exceptions authorized. A passing package audit does not prove OS security.
- Remaining: install-time hash enforcement, scan results/remediation, final regression, qualified target Mac (P), second independent audit. No merge or trading. Bypass frozen. 
