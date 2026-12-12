# Data Provenance and Licensing

1. **MONROE Mobile Broadband Coverage Archive (Norway)**
   - Source: A. Lutu, Y. R. Siwakoti, O. Alay, D. Baltrunas, and A. Elmokashfi, *MONROE Profiling Mobile Broadband Coverage*, Version 1, Zenodo, 2016 (DOI: `10.5281/zenodo.47707`).
   - Derived inputs stored in `monroe_input/cov_all_*.csv` cover Oslo-Trondheim and seven transfer directions.

2. **Ofcom Connected Nations 2019 Yellow Trains LTE Data (United Kingdom)**
   - Source: Ofcom, *Connected Nations 2019 Yellow Trains Data: LTE Measurements from June 2018 to June 2019*, published under the UK Open Government Licence v3.0.
   - Derived paired operator bins are stored in `journal_jcte/evidence/ofcom_paired_coverage.csv`, with slice byte ranges and SHA-256 fingerprints recorded in `journal_jcte/evidence/ofcom_slice_manifest.json`.

3. **Software and Generated Artifacts**
   - Original simulation, scheduling, plotting, and verification code in this repository is released under the MIT License (`LICENSE`).
