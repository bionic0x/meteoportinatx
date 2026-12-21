# WFJ accepted-step remeshing prototype

One conservative split or homogeneous sibling merge per accepted snapshot. Root lineage prevents coarsening across native interfaces. A prescribed thermal/liquid gradient monitor selects splits with cell-depth and layer-count limits. No state extrapolation, no time advancement, no change to permeability. Exact homogeneous sibling coarsening is intentionally restrictive to avoid artificial phase mixing.

Not yet wired into H11 replay. The next integration must remap accepted dual-domain states, checkpoint lineage, pending surface water, geometry and thermal/hydraulic stability limits; demonstrate unchanged legacy behavior and restart equivalence. SSA/hysteresis/ice tags are rejected until conservative remap is defined. Run 68-layer and initial adaptive comparison before choosing a runtime monitor. No calibration or physical validation.
