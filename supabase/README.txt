How to run (recommended order):
  1) 01_extensions_and_initial_tables.sql
  2) 02_converted_dump_part_001.sql ... 02_converted_dump_part_010.sql
  3) 99_optimize_indexes.sql

Notes:
  - All parts are standard PostgreSQL, suitable for Supabase SQL editor or psql.
  - If any part fails, note the error line and re-run after fixing that part only.
  - If your workload relied on "INSERT OR REPLACE", consider rewriting those to "INSERT ... ON CONFLICT (...) DO UPDATE".