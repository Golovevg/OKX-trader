# G1 remediation batch 1
G1-009: account gate precedes market budget/exposure early returns.
G1-010: persist highest trusted fresh offline snapshot equity peak independently of accepted orders; preserve across restart/reconfiguration. Existing databases have no historical peak: migration cannot reconstruct historical equity; external verification remains necessary.
G1-011: fingerprint full offline approved instrument specifications and allocation, check atomically against persisted token.
G1-012: exact Decimal zero checks for recovery, no SQLite REAL cast.
G1-013: process-local fail-closed storage fault latch; SQLite error propagates, subsequent reservations denied. Persistent fault recording cannot be guaranteed on failed disk. External process supervisor and single-writer deployment still required.
Five regression tests. No actual trading or configuration approval, no default allocation. G1-001–008 and complete system audit remain open.