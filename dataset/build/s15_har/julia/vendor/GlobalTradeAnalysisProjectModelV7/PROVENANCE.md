# Vendored GlobalTradeAnalysisProjectModelV7 0.1.11 with one calibration fix

- Base: the registered package 0.1.11 (git-tree-sha1 ae0a7b229ca18650e83e99d14a00c1343203f0c3, the version the S15/S16 suite used through beta v6), `src/`, `Project.toml` and `LICENSE` copied unchanged.
- One change: `src/generate_calibration_inputs.jl` carries the reviewed calibration fix from this repository's model code, commits f32a315 and c404575 on an internal branch ("free the share of the first commodity each agent buys", picked by the model's delta masks as CAL-I does). The file equals that commit's file byte for byte. No other file differs from 0.1.11.
- Why vendored: the model package in this repository is the repository root, so pinning it by git URL clones the whole repository (several GB). Independently reviewed GO (REVIEW_independent_v6.md §25-27, 30 Oct 2026).
