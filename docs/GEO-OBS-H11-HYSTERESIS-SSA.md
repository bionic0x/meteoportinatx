# H11 · hydraulic memory and SSA aging (shadow constitutive sensitivity)

Local opt-in hypothesis only. Two prescribed van Genuchten alpha values at common n; continuous convex scanning weight moves toward wetting/drying main curves as effective saturation changes. At residual saturation head is undefined and conductivity zero. Not a calibrated scanning curve or Richards solver. Conductivity uses the existing SSA/density permeability hypothesis; it does not yet include independent hydraulic conductivity hysteresis.

SSA relaxes monotonically to a prescribed positive floor, with explicit dry/wet timescales blended by volumetric liquid water. This is a bounded first-order aging sensitivity, not a validated metamorphism law; it excludes temperature-gradient growth, new snow, grain-specific evolution and measured SSA assimilation. No flux or energy change is applied. Require accepted-step chronology and layer identity; do not carry memory across remeshing without a conservative, independently checked remap of SSA/ice surface area and reversal state.

ES: el módulo queda aislado. No modifica H11, no fija parámetros científicos, no valida LYSI. Antes del acoplamiento, ensayar ciclos húmedo-seco, observaciones SSA/LWC y conservación al remallar, y comparar con la hipótesis sin memoria.
