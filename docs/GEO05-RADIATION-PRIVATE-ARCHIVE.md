# GEO-05 · durable private evidence / evidencia privada duradera

Extend the existing opt-in main-only radiation preservation workflow (#334) with the five exact GEO-05 source and result ZIPs. No new credentials, public release, schedule, or NWP requests.

| Artifact | Run | ID | Expiry UTC |
|---|---:|---:|---|
| Paired forcing | 50471532961 | 17302904226 | 2027-01-18 09:38 |
| Physical and thermal plan | 50322625501 | 17238009090 | 2027-01-17 15:06 |
| Directional horizons | 50474709033 | 17304133904 | 2027-01-18 10:11 |
| Direct shadow replay | 50477975713 | 17305798060 | 2027-01-18 10:46 |
| Tilted sky replay | 50478625211 | 17306023376 | 2027-01-18 10:54 |

Each entry pins original byte count and upload SHA-256. Existing private copies are read and hash-checked before attempting the temporary Actions source. Conflicting metadata or readback bytes fail closed; no overwrite. New downloads also validate ZIP CRC before persistence. The existing two ALP radiation paths remain unchanged.

ES: preservación de los ZIP originales y resultados derivados. El workflow solo escribe en el Drive privado ya configurado y con GDRIVE_ARCHIVE activo. Pendiente CI e integración, y verificación real de los cinco recibos. Los workflows GEO-05 todavía necesitan una vía de restauración desde este archivo: conservar los bytes no equivale a haber migrado sus dependencias.
