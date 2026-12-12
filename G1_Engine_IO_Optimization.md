# Engine I/O optimization, phase 2

Parent 41e8054671304d771f1f792bf24017ffca3f07ee. Preserve explicit disk-backed caches, immutable history, every checkpoint boundary, FULL synchronous history, file/directory fsync and previous snapshot backup. No changes to capital, trade signals, execution or risk gates.

Changes:
- bounded latest-fill preview: two SQLite SELECTs (fill window + order batch), versus 1+2N (up to 201) in the previous implementation. Missing order still fails; original order and Decimal serialization preserved. Non-disk simulator path unchanged.
- disposable cache insert: use one INSERT ON CONFLICT(key) DO NOTHING for new keys; update only differing existing payload. Preserve rowid iteration order and counts. No relaxation of durable history writes.
- tests for bounded queries, missing order, repeated values, count, insertion order, duplicate tuple keys and batch chunking.

These are reductions in SQL operations and redundant cache writes, not proof of reduced physical disk writes or lower cycle latency. Benchmark base/candidate on exact Mac with the same 10,000-cycle synthetic workload and reverse-order repetitions. Keep original memory acceptance criteria. Pressure reclamation and orphan-cache lifecycle remain separate tasks; no automatic deletion of crash leftovers. No live trading.
