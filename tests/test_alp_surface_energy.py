import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_surface_energy import Pack, step, SIGMA, LF, LS, CI, MAX_BULK_COLD_K


class SurfaceEnergyTest(unittest.TestCase):
    def forcing(self, **kw):
        return dict(sw=0, lw=SIGMA*273.15**4, surface_c=0, albedo=.8,
                    sensible=0, latent=0, ground=0, rain_heat=0,
                    vapor_kg=0, **{}) | kw

    def test_equilibrium(self):
        p, d = step(Pack(100, 0, 0), **self.forcing())
        self.assertAlmostEqual(p.ice, 100)
        self.assertAlmostEqual(d["energy_residual_j_m2"], 0)

    def test_warm_before_melt(self):
        p, d = step(Pack(100, 0, LF), **self.forcing(sensible=2*LF/3600))
        self.assertAlmostEqual(p.ice, 99)
        self.assertAlmostEqual(p.cold, 0)
        self.assertAlmostEqual(d["melt_kg_m2"], 1)

    def test_refreeze(self):
        p, d = step(Pack(100, 2, 0), **self.forcing(sensible=-3*LF/3600))
        self.assertAlmostEqual(p.ice, 102)
        self.assertAlmostEqual(p.cold, LF)
        self.assertAlmostEqual(d["energy_residual_j_m2"], 0)

    def test_partial_refreeze_remains_valid_for_next_step(self):
        p, d = step(Pack(100, 4, 0), **self.forcing(
            sensible=-690443.8506959326/3600))
        self.assertGreater(p.liquid, 0)
        self.assertEqual(p.cold, 0)
        self.assertAlmostEqual(d["energy_residual_j_m2"], 0)
        next_pack, _ = step(p, **self.forcing())
        self.assertEqual(next_pack, p)

    def test_complete_melt(self):
        p, d = step(Pack(1, 0, 0), **self.forcing(sensible=2*LF/3600))
        self.assertEqual(p, Pack(0, 0, 0))
        self.assertAlmostEqual(d["runoff_kg_m2"], 1)
        self.assertAlmostEqual(d["unallocated_j_m2"], LF)

    def test_sublimation(self):
        p, d = step(Pack(100, 0, 0), **self.forcing(latent=-LS/3600, vapor_kg=-1))
        self.assertAlmostEqual(p.ice, 99)
        self.assertAlmostEqual(d["mass_residual_kg_m2"], 0)

    def test_latent_mismatch(self):
        with self.assertRaises(ValueError):
            step(Pack(100, 0, 0), **self.forcing(vapor_kg=-1))

    def test_missing_flux(self):
        with self.assertRaises(ValueError):
            step(Pack(100, 0, 0), **self.forcing(sw=None))

    def test_bare(self):
        with self.assertRaises(ValueError):
            step(Pack(0, 0, 0), **self.forcing())

    def test_initial_cold_domain(self):
        with self.assertRaisesRegex(ValueError, "bulk cold deficit"):
            step(Pack(1, 0, CI*MAX_BULK_COLD_K+1), **self.forcing())

    def test_cooling_small_pack_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "bulk cold deficit"):
            step(Pack(1, 0, 0), **self.forcing(sensible=-300))

    def test_cold_mass_exchange_requires_enthalpy(self):
        for vapor in (-.1, .1):
            with self.assertRaisesRegex(ValueError, "sensible enthalpy"):
                step(Pack(100, 0, CI), **self.forcing(
                    vapor_kg=vapor, latent=vapor*LS/3600))

    def test_valid_cold_domain_boundary(self):
        p, d = step(Pack(1, 0, CI*MAX_BULK_COLD_K), **self.forcing())
        self.assertAlmostEqual(p.cold, CI*MAX_BULK_COLD_K)
        self.assertAlmostEqual(d["energy_residual_j_m2"], 0)

    def test_vapor_loss_uses_remaining_ice_for_final_cold_domain(self):
        # Start temperate; prescribe 1 kg sublimation leaving only 1 kg ice.
        # Offset latent cooling so the final deficit is exactly at the cutoff.
        dt = 3600
        cutoff = CI*MAX_BULK_COLD_K
        forcing = self.forcing(vapor_kg=-1, latent=-LS/dt,
                               sensible=(LS-cutoff)/dt)
        p, d = step(Pack(2, 0, 0), **forcing)
        self.assertAlmostEqual(p.ice, 1)
        self.assertAlmostEqual(p.cold, cutoff)
        self.assertAlmostEqual(d["energy_residual_j_m2"], 0)
        forcing["sensible"] -= 1/dt
        with self.assertRaisesRegex(ValueError, "bulk cold deficit"):
            step(Pack(2, 0, 0), **forcing)
