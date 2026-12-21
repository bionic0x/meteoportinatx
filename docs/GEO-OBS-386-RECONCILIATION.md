# GEO-OBS #386 — controlled reconciliation / reconciliación controlada

Frozen native head: `e35bd8299e2391dbf812fa37af75b81492b151ec`, tree `530c31cfa5915edc32a712f0a18fe49f7c3900a7`. Experimental target: `e4217d39797f2abe9b197249f5f9e70ff7bf6cbc`, tree `094fcf12598ce5af9df4ad38679db65d78a65f31`. Both complete recursive trees, no truncation. Source list: all 84 paths reported by #386; identical means exact mode/type/blob, not scientific equivalence. No absent path has an identical blob at an alternate path in the target. 77 absent, 5 divergent, 2 identical. This is a historical snapshot, not an assertion about later commits.

Six reviewed existing public documentation blobs are staged unchanged in #621 as historical scientific/transport contracts. Do not treat their dated status statements as current operational evidence. No native workflow, script, fixture or raw scientific data imported here; no protected environment, credential, quota, publication, ledger or gate change. Native head and all receipts retained. #624/#828/#831 still depend on the native branch. Do not wholesale merge #386 or remove its branch. The other five divergent paths retain the experimental version pending semantic review; the current browser test includes weekday punctuation cases. Absence does not prove a function is missing or safely replaceable. Review native dependency closure and permissions before any additional code transfer. #259/#501 remain open; #621's independent evidence gate and exact current-base CI required; no physical promotion. The #612 postmerge gate was cancelled, not passed, and must be independently resolved.

ES: seis contratos documentales históricos, copia exacta; se mantiene aislada la adquisición nativa. El inventario no certifica equivalencia funcional, validación científica ni aceptación alpha. Los 30 workflows ausentes quedan fuera de este candidato por diseño preventivo, pendientes de auditoría individual. No se elimina ningún original.

| Path | Native blob SHA | Experimental blob SHA | State | Disposition |
|---|---|---|---|---|
| `.github/workflows/alp-xema-march-protected.yml` | `81828dacb7bd77a9323abaef248b6461098a008b` | `-` | ABSENT | KEEP_NATIVE_WORKFLOW_ISOLATED |
| `.github/workflows/geo-obs-08-openeo-offline.yml` | `a0b85a61930639c4f2a01840974b7f6cbd8f592c` | `8589c7775465a1f04e6107d4e4c4eb3cbbf01514` | DIVERGENT | KEEP_RELEASE_PENDING_REVIEW |
| `.github/workflows/geo-obs-16-seasonal-native.yml` | `eed21b4e8ee20e35d2e9b45baf90777c1cd35303` | `-` | ABSENT | KEEP_NATIVE_WORKFLOW_ISOLATED |
| `.github/workflows/geo-obs-19-seasonal-b.yml` | `6f76223003731b7e230e589471e10ad16b546f0b` | `-` | ABSENT | KEEP_NATIVE_WORKFLOW_ISOLATED |
| `.github/workflows/geo-obs-20-xema-history.yml` | `56aacf3ee16f396c4d05d24d70c42bea17468825` | `-` | ABSENT | KEEP_NATIVE_WORKFLOW_ISOLATED |
| `.github/workflows/geo-obs-22-native-offset-anchor.yml` | `4adb41374fd14f43af9401222c97fd01fc21854d` | `-` | ABSENT | KEEP_NATIVE_WORKFLOW_ISOLATED |
| `.github/workflows/geo-obs-24-xema-seasonal-b.yml` | `262a26ed5e61e040317fd242b30a07ade4d9b1fc` | `-` | ABSENT | KEEP_NATIVE_WORKFLOW_ISOLATED |
| `.github/workflows/geo-obs-25-targeted-jp2.yml` | `730be7f96efec19735f3f5f0196e626efa870234` | `-` | ABSENT | KEEP_NATIVE_WORKFLOW_ISOLATED |
| `.github/workflows/geo-obs-26-spring-melt.yml` | `51a5d30af3fac4fd5c52aa1a7fb4be5e1a33d5a6` | `-` | ABSENT | KEEP_NATIVE_WORKFLOW_ISOLATED |
| `.github/workflows/geo-obs-28-spring-xema.yml` | `89446c4a9c5fbaac34c43d7bf4a1782c5f2153d1` | `-` | ABSENT | KEEP_NATIVE_WORKFLOW_ISOLATED |
| `.github/workflows/geo-obs-30-spring-meteo.yml` | `2cc11807952c4e3632a593e07529afb9de9e40d8` | `-` | ABSENT | KEEP_NATIVE_WORKFLOW_ISOLATED |
| `.github/workflows/geo-obs-32-missing-era5-land.yml` | `79eeab296a216a07e768a78d86f1b88a71de475f` | `-` | ABSENT | KEEP_NATIVE_WORKFLOW_ISOLATED |
| `.github/workflows/geo-obs-33-march-reflectance.yml` | `305cef678c4a3df98291190b5fde0b3deb913034` | `-` | ABSENT | KEEP_NATIVE_WORKFLOW_ISOLATED |
| `.github/workflows/geo-obs-35-b11-recovery.yml` | `3e5e82dd40655ab2cd21cc28dbcacd2c699367b9` | `-` | ABSENT | KEEP_NATIVE_WORKFLOW_ISOLATED |
| `.github/workflows/geo-obs-41-l1c-toa.yml` | `33df31d37b38b8d0f50ea2e790b33af15e9269f5` | `-` | ABSENT | KEEP_NATIVE_WORKFLOW_ISOLATED |
| `.github/workflows/geo-obs-43-toa-green-swir.yml` | `c973b7f5beb2e28eda1a3f7c287a40a272771c27` | `-` | ABSENT | KEEP_NATIVE_WORKFLOW_ISOLATED |
| `.github/workflows/geo-obs-45-toa-red-nir.yml` | `43bcc37ea67584b959942c1aad66bd0a695ec2b2` | `-` | ABSENT | KEEP_NATIVE_WORKFLOW_ISOLATED |
| `.github/workflows/geo-obs-47-toa-complement.yml` | `67fb0db173aebc9ff5b26d0dcdebeafda318ea43` | `-` | ABSENT | KEEP_NATIVE_WORKFLOW_ISOLATED |
| `.github/workflows/geo-obs-47-toa-wide-nir.yml` | `a3cf5dac245d11f7ae7b4e141d6b7c95fdad7f67` | `-` | ABSENT | KEEP_NATIVE_WORKFLOW_ISOLATED |
| `.github/workflows/geo-obs-53-independent-toa.yml` | `9aed9df5c6baa23ad40b3a10300030064c785596` | `-` | ABSENT | KEEP_NATIVE_WORKFLOW_ISOLATED |
| `.github/workflows/geo-obs-61-cmems-native-lineage.yml` | `79ffcfb91fa85319ecbe1580ca7505c8ad3dd4bb` | `-` | ABSENT | KEEP_NATIVE_WORKFLOW_ISOLATED |
| `.github/workflows/geo-obs-62-medsea-protected.yml` | `239bb6770301ee7b24a3fe98db51cf91a3ce5bd2` | `-` | ABSENT | KEEP_NATIVE_WORKFLOW_ISOLATED |
| `.github/workflows/geo-obs-70-medsea-profile-only.yml` | `506cbf1ee51cf2cfa65050f82bd9e860bdcba65a` | `-` | ABSENT | KEEP_NATIVE_WORKFLOW_ISOLATED |
| `.github/workflows/geo-obs-71-salinity.yml` | `609fce80ac11289a5620ce770094e16dd320b341` | `-` | ABSENT | KEEP_NATIVE_WORKFLOW_ISOLATED |
| `.github/workflows/geo-obs-cmems-protected.yml` | `89e170251757a21a1ddf447fc6deb905a07bdd6b` | `-` | ABSENT | KEEP_NATIVE_WORKFLOW_ISOLATED |
| `.github/workflows/geo-obs-e2-synthetic.yml` | `0e55aad3610faea9d326d40e0eb15d124ef2b2bd` | `76261203680b9199dcd129b1f1802459218be2a9` | DIVERGENT | KEEP_RELEASE_PENDING_REVIEW |
| `.github/workflows/geo-obs-s2-cloud-admissibility.yml` | `81140b8fcf859e8430f888e9cef6dde4842db2a3` | `-` | ABSENT | KEEP_NATIVE_WORKFLOW_ISOLATED |
| `.github/workflows/geo-obs-s2-historical-baselines.yml` | `9456f6c7578db6a506ff2daa2b0b72271df21362` | `-` | ABSENT | KEEP_NATIVE_WORKFLOW_ISOLATED |
| `.github/workflows/geo-obs-s2-morphology-holdout.yml` | `7b3b8efc8ae55a2d5efaabed9b8d6cf8560f71ff` | `-` | ABSENT | KEEP_NATIVE_WORKFLOW_ISOLATED |
| `.github/workflows/geo-obs-s2-native-qa.yml` | `d7ea39ebb80bd81c96ecb565e37d582deabb1143` | `-` | ABSENT | KEEP_NATIVE_WORKFLOW_ISOLATED |
| `.github/workflows/geo-obs-s2-native-toa-indexed.yml` | `aea29f0318f31dbced12e1c44fc9f5de59f380a4` | `-` | ABSENT | KEEP_NATIVE_WORKFLOW_ISOLATED |
| `.github/workflows/geo-obs-s2-native-toa.yml` | `8c4be1d78ea28010c91484f5f603e98fb0c33408` | `-` | ABSENT | KEEP_NATIVE_WORKFLOW_ISOLATED |
| `docs/GEO-OBS-01.md` | `ba21b1fcdb370e53924cc19d12dc25c73e531dea` | `55cd0c1728b4f3d779c51175dd73069f9231d031` | DIVERGENT | KEEP_RELEASE_PENDING_REVIEW |
| `docs/GEO-OBS-10-MORPHOLOGY-HOLDOUT.md` | `f85ced688cff7ac3b8319ee8691367ed2fc0d785` | `-` | ABSENT | STAGED_HISTORICAL_DOC |
| `docs/GEO-OBS-12-HISTORICAL-BASELINES.md` | `9591e44f53a0c6715a52b6f73a2c906fee4d6a4e` | `-` | ABSENT | STAGED_HISTORICAL_DOC |
| `docs/GEO-OBS-14-CLOUD-ADMISSIBILITY.md` | `928273850115346a0416e9a43d16211b6bf90cf2` | `-` | ABSENT | STAGED_HISTORICAL_DOC |
| `docs/GEO-OBS-NATIVE-QUALITY-MASKS.md` | `ab47f0682338b1a26140a6681d3c8bf8bddffd69` | `-` | ABSENT | STAGED_HISTORICAL_DOC |
| `docs/GEO-OBS-NATIVE-TOA-INDEXED.md` | `aea8bcd9923180505a6bb40ab3743182675dc6e3` | `-` | ABSENT | STAGED_HISTORICAL_DOC |
| `docs/GEO-OBS-NATIVE-TOA.md` | `f39e41b9e313fab1500789bd8f3d1a12099aa6df` | `-` | ABSENT | STAGED_HISTORICAL_DOC |
| `docs/datos/geo-obs/prospective-requests/2026-12-21.json` | `1579314b4adeaaeb86b1f33330f461989cc6c050` | `-` | ABSENT | DATA_PROVENANCE_REVIEW |
| `scripts/alp_xema_causal_support.py` | `84bef1adfc47b3159a3ce88c5615b5b81d85f34b` | `-` | ABSENT | NATIVE_DEPENDENCY_REVIEW |
| `scripts/alp_xema_march_protected.py` | `65cb7e3693b7d3feb58f43e2cc332791675ff575` | `-` | ABSENT | NATIVE_DEPENDENCY_REVIEW |
| `scripts/alp_xema_sar_march.py` | `6d38d4e490b5b3ca39b126df6c18a2853521e8f9` | `6d38d4e490b5b3ca39b126df6c18a2853521e8f9` | IDENTICAL | KEEP_EXISTING |
| `scripts/cmems_toolbox_guard.py` | `5fdcaddc312ac74871fdb713b3dfd88a07f93377` | `5fdcaddc312ac74871fdb713b3dfd88a07f93377` | IDENTICAL | KEEP_EXISTING |
| `scripts/geo_obs_16_seasonal_native.py` | `ea705488e227de1536f02afaa4241217e32e7a6e` | `-` | ABSENT | NATIVE_DEPENDENCY_REVIEW |
| `scripts/geo_obs_19_seasonal_b.py` | `6d8de99bb9a74ab4a095041e77c449a838a9b549` | `-` | ABSENT | NATIVE_DEPENDENCY_REVIEW |
| `scripts/geo_obs_20_xema_history.py` | `4447eccefacc9546823611d953de60c9cec55c8e` | `-` | ABSENT | NATIVE_DEPENDENCY_REVIEW |
| `scripts/geo_obs_22_native_offset_anchor.py` | `f992299c7d705480617fc9406541688e044da30c` | `-` | ABSENT | NATIVE_DEPENDENCY_REVIEW |
| `scripts/geo_obs_24_xema_seasonal_b.py` | `70170233fba073c14661ab84105abc8e6c183c3c` | `-` | ABSENT | NATIVE_DEPENDENCY_REVIEW |
| `scripts/geo_obs_25_targeted_jp2.py` | `8d8e536c953aa7032fbda527e0a16c46ea1d6fce` | `-` | ABSENT | NATIVE_DEPENDENCY_REVIEW |
| `scripts/geo_obs_26_spring_melt.py` | `44414ab04e60e0b139d361da7b27744832b313e4` | `-` | ABSENT | NATIVE_DEPENDENCY_REVIEW |
| `scripts/geo_obs_28_spring_xema.py` | `396a8d48e1250d75c254c7cd800a871a8d08efcc` | `-` | ABSENT | NATIVE_DEPENDENCY_REVIEW |
| `scripts/geo_obs_30_spring_meteo.py` | `bbde417a9e761d3a8838dad59543afbcaa9300eb` | `-` | ABSENT | NATIVE_DEPENDENCY_REVIEW |
| `scripts/geo_obs_32_missing_era5_land.py` | `fa5a5cb009fe090312901e57c83bf56cc20f1143` | `-` | ABSENT | NATIVE_DEPENDENCY_REVIEW |
| `scripts/geo_obs_33_march_reflectance.py` | `08a6953e8c5ef2d19e8dd963b4021f8f93bc7952` | `-` | ABSENT | NATIVE_DEPENDENCY_REVIEW |
| `scripts/geo_obs_35_b11_recovery.py` | `4fa2cf22226f2159247f26c6d39ba23206869ddd` | `-` | ABSENT | NATIVE_DEPENDENCY_REVIEW |
| `scripts/geo_obs_41_l1c_toa.py` | `6557af05dcc93b60dece22fc586973f6416ff2ba` | `-` | ABSENT | NATIVE_DEPENDENCY_REVIEW |
| `scripts/geo_obs_43_toa_green_swir.py` | `67f08ec04e9faa7a818ba239830fcfb5d8b67ba1` | `-` | ABSENT | NATIVE_DEPENDENCY_REVIEW |
| `scripts/geo_obs_45_toa_red_nir.py` | `dca7a6e2824a60ce453e360f031085fb6267a110` | `-` | ABSENT | NATIVE_DEPENDENCY_REVIEW |
| `scripts/geo_obs_47_toa_complement.py` | `cffad28363101fe0e97ca4169896ff1ff6a8b3d0` | `-` | ABSENT | NATIVE_DEPENDENCY_REVIEW |
| `scripts/geo_obs_53_independent_toa.py` | `0cded725601807c15a54f7c03f76d31a5b403002` | `-` | ABSENT | NATIVE_DEPENDENCY_REVIEW |
| `scripts/geo_obs_59_marine_context.py` | `9bf15b8430221a93995e321def83be1be26dfa7b` | `7569b1757f5a4725ad75a07a86ac8fb2e6ac9cb1` | DIVERGENT | KEEP_RELEASE_PENDING_REVIEW |
| `scripts/geo_obs_61_cmems_native_lineage.py` | `496ac7a88f7882a3ab708e5ff15910ed22a77adc` | `-` | ABSENT | NATIVE_DEPENDENCY_REVIEW |
| `scripts/geo_obs_62_medsea_protected.py` | `b89d358e1c02d3f4fa2e9ea3fbaf69716e3e95c6` | `-` | ABSENT | NATIVE_DEPENDENCY_REVIEW |
| `scripts/geo_obs_70_medsea_profile_only.py` | `5e9c9828de02e7bb61f782d0ba65dff0dc19c4df` | `-` | ABSENT | NATIVE_DEPENDENCY_REVIEW |
| `scripts/geo_obs_71_salinity.py` | `f25679677e00faa2a1d7575fb0507820aa26aac2` | `-` | ABSENT | NATIVE_DEPENDENCY_REVIEW |
| `scripts/geo_obs_72_pair_provenance.py` | `ae39aa4e5af11fd54def84797caedc127f0efd2d` | `-` | ABSENT | NATIVE_DEPENDENCY_REVIEW |
| `scripts/geo_obs_73_medsea_layers.py` | `9dfbaa9e29a9864f577aa41291d9f66ff5f8ce4d` | `-` | ABSENT | NATIVE_DEPENDENCY_REVIEW |
| `scripts/geo_obs_74_medsea_202611_protected.py` | `f9c3245a222837218f8e82b6d0bb744e83f54875` | `-` | ABSENT | NATIVE_DEPENDENCY_REVIEW |
| `scripts/geo_obs_75_medsea_vertical_support.py` | `16270b638070f2aa7c95f10b5c64c3828dd98189` | `-` | ABSENT | NATIVE_DEPENDENCY_REVIEW |
| `scripts/geo_obs_76_medsea_gradients.py` | `939db549efc7d52701f84850bc3bb83f6de5661b` | `-` | ABSENT | NATIVE_DEPENDENCY_REVIEW |
| `scripts/geo_obs_atmosphere_recurrent.py` | `186903e9ef0b717b6cdbc9706c11f6cb72505d46` | `-` | ABSENT | NATIVE_DEPENDENCY_REVIEW |
| `scripts/geo_obs_cmems_protected.py` | `64d6d7857633e2ebe1b17c80f5162b8a147e550e` | `-` | ABSENT | NATIVE_DEPENDENCY_REVIEW |
| `scripts/geo_obs_medsea_terms_seed.py` | `64b4bd6767562f920fc76201f9c3891b31a5d8d3` | `-` | ABSENT | NATIVE_DEPENDENCY_REVIEW |
| `scripts/geo_obs_s2_cloud_admissibility.py` | `19f58ad39910b9abd26ad5290b96ff2a851b0aae` | `-` | ABSENT | NATIVE_DEPENDENCY_REVIEW |
| `scripts/geo_obs_s2_historical_baselines.py` | `2336a2a226d62d131843e78fbd9d3f1c8bf0b0be` | `-` | ABSENT | NATIVE_DEPENDENCY_REVIEW |
| `scripts/geo_obs_s2_morphology_holdout.py` | `4dc0a2766d49d72bc2fcd90df1605d478c36a72c` | `-` | ABSENT | NATIVE_DEPENDENCY_REVIEW |
| `scripts/geo_obs_s2_native_toa.py` | `d14d42773553b430bf0df4525172730221ffc49e` | `-` | ABSENT | NATIVE_DEPENDENCY_REVIEW |
| `scripts/geo_obs_s2_native_toa_indexed.py` | `a448e043afdab77f2124fbdf7397a0a27fcf94b4` | `-` | ABSENT | NATIVE_DEPENDENCY_REVIEW |
| `scripts/geo_obs_s2_quality_masks.py` | `e58ce7ea11332e380b1dd3e394b1e66ca89b087a` | `-` | ABSENT | NATIVE_DEPENDENCY_REVIEW |
| `tests/fixtures/xema-march-public-receipt.zip.b64` | `211b7eb3810d6bd16f29bbb2cb45e4ce295e9531` | `-` | ABSENT | FIXTURE_TEST_REVIEW |
| `tests/test_geo_obs_medsea_layers.py` | `665a738c1c4a5c3eaa265d1ae96d968cb8d261bf` | `-` | ABSENT | FIXTURE_TEST_REVIEW |
| `tests/test_geo_obs_pair_provenance.py` | `d50e48c8d0ab0e19753070dec50e38eb517e4329` | `-` | ABSENT | FIXTURE_TEST_REVIEW |
| `tests/test_pirineo_v2_browser.py` | `b1b9939a68bd2b6e78379d895ec0965aa49e8a36` | `85879045387e4d9642baa8285951e9c101c0fbe4` | DIVERGENT | KEEP_RELEASE_PENDING_REVIEW |
