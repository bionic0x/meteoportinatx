# GEO-05 — offline import of the dated Andorra PBF

#408 merged after passing implementation CI. The live acquisition returned UNKNOWN (network unreachable); no lift data were obtained. This module separates acquisition from verified parsing without further HTTP attempts. Supply the original andorra-261215.osm.pbf and andorra-261215.osm.pbf.md5 from the declared Geofabrik dated source through an authorized connection, plus explicit SHA-256 of the acquired bytes. The local checksum does not independently authenticate the provider; record download provenance separately. Preserve the original source files, header and hashes. The timestamp in the header must be reviewed before describing the capture date.

Install osmium==4.2.0 in the local environment, then from the repository root:

```bash
git cat-file blob 36b6df6bde2cdbf3bf6f1865224ef3622a4e7e62 > grandvalira-frozen.geojson
python scripts/geo05_pbf_offline_import.py \
  --pbf /path/andorra-261215.osm.pbf \
  --checksum /path/andorra-261215.osm.pbf.md5 \
  --expected-sha256 <64-lowercase-hex-digest> \
  --boundary grandvalira-frozen.geojson \
  --out-dir /path/new-import-directory
```

The output directory must not already exist. The importer validates the exact frozen boundary, fixed filenames, 16 MiB PBF limit, 1024-byte sidecar limit, MD5 and explicit SHA-256. It copies verified bytes before parsing, preserves original files and writes a receipt on ordinary input or parser failure. Exit 2 if not CAPTURED_CANDIDATES. No network calls. Reuses existing topology functions and exact OSM node identity, no snapping, no claim of official lift counts, no operational graph. Five new synthetic contracts exercise the importer with a mocked parser; a sixth generates and parses a real synthetic PBF with osmium, and three inherited topology tests check shared IDs. The dedicated workflow installs osmium; the minimal suite skips only the optional real-format test. The synthetic PBF is not actual resort data. Real data and snapshot/header review remain required.

ES — adquisición geográfica desacoplada; entrada local verificada y salida no operativa. No datos brutos en git. Conservar atribución ODbL / © OpenStreetMap contributors y revisar licencia antes de distribuir bases derivadas. No modificar producción.
