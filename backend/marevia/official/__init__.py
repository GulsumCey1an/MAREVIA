"""Official EGETHON 2026 competition integration (package `paket_v1_kalan`).

- package.py   locate the official package, load its helper code (bogaz.py, harita_kontrol.py) UNMODIFIED
- scenario.py  official scenario JSON parser + causal traffic view (no access to records later than sim time)
- geo.py       official ENC map raster/ray features, reference axis lookups
- features.py  causal decision features (shared by training and runtime)
- dataset.py   training table from kesilmis_gecisler.csv + daily AIS traffic; leakage-safe split
- model.py     trained imitation policy (course/speed), artifacts, inference
- safety.py    deterministic safety shield around the trained policy
- runner.py    official 30 s scenario runner (AI / unassisted baseline / recorded), metrics, export
- cli.py       offline command line interface
"""
