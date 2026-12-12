# Timely Witnessing of Railway Dispatch Receipts under a Transmission Budget

Replication code, derived radio-coverage inputs, cryptographic prototype checks, and figure scripts for:

> Xinhao Wang and Zhida Guo, *Timely Witnessing of Railway Dispatch Receipts under a Transmission Budget*, School of Economics and Management, Dalian Jiaotong University.

## Scope

This repository reproduces the analytical checks, synthetic discrete-event simulations, SM2/SM3 signed-prefix integration tests, Norwegian passenger-train (MONROE) replays, British engineering-train (Ofcom) replays, ten-placement shared-dependency sensitivity checks, offline mixed-integer linear programming bounds, and publication figures (Figs. 1, 2, and Supplementary Fig. S1).

All wireless-replay experiments use public mobile-train cellular measurements as intermittent-contact stress tests under modeled receipt arrivals, witness dependencies, and delivery draws.

## Requirements

- Python 3.10+ (`numpy`, `matplotlib`, `Pillow`, and Python `hashlib` SM3 support)
- OpenSSL CLI (tested with OpenSSL 3.5.5) for `checkpoint_demo.py` and `sm2_demo.py`
- `scipy` (`scipy.optimize.milp`) for optional re-solving of the offline hindsight benchmarks

## Quick Start

From the repository root:

```bash
python -B reproduce/reproduce_table1_uk_figs1.py
python -B reproduce/reproduce_topology_and_uk_boundary.py
python -B reproduce/reproduce_figures.py
python -B reproduce/verify_all.py
python -B -m unittest discover -p "test_*.py"
python -B checkpoint_demo.py --openssl openssl --out checkpoint_recheck.json
```

On Windows PowerShell, pass the full path to an OpenSSL 3.x executable to `--openssl` if `openssl` is not on `PATH`.

## Repository Layout

- `reproduce/`: Entry-point scripts regenerating Tables 1, 4, 5, ten-placement sensitivity outputs, and Figs. 1, 2, S1.
- `reproduce_outputs/`: Reference tabular outputs generated from a single integer-sorted run.
- `figures/`: Publication-ready figures (`PNG`, `SVG`, and 600 dpi `CMYK TIFF`).
- `monroe_input/` and `journal_jcte/evidence/`: Derived MONROE and Ofcom coverage logs and archived benchmark tables.
- `checkpoint_demo.py`, `sm2_demo.py`, `fault_sets.py`: SM2/SM3 prefix-chain verification prototype.
- `REPRODUCTION_MANIFEST.md`: Table-by-table and figure-by-figure mapping of inputs, offsets, commands, and expected outputs.
- `DATA.md`: Provenance and licensing of external radio-coverage archives.
- `SHA256SUMS.txt`: File-level SHA-256 checksums.
