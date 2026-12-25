# vNext prototype: map first, with 3D terrain and a short «Today» page

Shorter English version of [README.md](README.md), which holds the full detail. **Not published on the website**, and it does not change the current consoles.

## Running it

```bash
python3 -m http.server 8765      # from the repository root
# http://localhost:8765/lab/vnext/            made-up weather on real terrain
# http://localhost:8765/lab/vnext/?reales     the map with the data the engine publishes
# http://localhost:8765/lab/vnext/hoy.html    «Today»: one point, one answer
# add &lang=en for English
```

`python3 scripts/build_vnext_preview.py --out <folder>` builds a self-contained copy. Add `--mapa` for the real-data map or `--hoy` for «Today». Copies do not update themselves, and they say so.

## Reading it

| Kind of data | How it looks |
|---|---|
| Official warning | White card, border in the colour of its level |
| Observed | Solid fill |
| Forecast | Dots: solid for snow, ring for rain, ring with a dot for mixed. A cross means precipitation whose type is unknown; a stroke means no data |
| Experimental diagnostic | Fine hatching |
| Interpolated | Only during playback, and labelled |
| Schematic scenario | Chalk lines: a drawing, not a forecast |
| Unknown | Grey hatching and the word «Unknown» |

## Where the real data come from

- **Rain, gusts and temperature:** the engine's Open-Meteo forecast. The map uses the grid; named places use their own series. If the grid falls back to a backup model, the page names it and says that the map and the point may disagree.
- **Rain, mixed or snow:** hourly snow line from the engine's ARPEGE profiles, compared with the terrain elevation. The map takes the profile of the nearest village or resort in the same drainage basin, within 12 km (assumption). Where there is none, the answer is «unknown».
- **Stations:** only those within 3 km and 200 m of elevation of a named place (assumption).
- **Official warnings:** for the chosen place, always «now», with no outline, because the engine only gives the name of the area.
- **Not available for the Pyrenees:** radar, pressure, warning outlines, wind direction on the grid, and the time of the model run.

If one part is missing or the parts do not match, nothing is drawn. Made-up data never replaces real data. After 6 hours (assumption) the map stops drawing the calculation and says why.

## Third parties and privacy

- Data come from this project's GitHub Pages site.
- Fonts are served from this site (`tipos/`, SIL OFL 1.1) and requested after the page has been painted. Google receives nothing. The current consoles still use Google Fonts.
- MapLibre is only requested from jsDelivr with `?motor=maplibre`, at a fixed version with an integrity check.
- No cookies and no local storage. The language is kept in the address. A shared link carries the chosen place, or a free point to about 100 m.

## Known limits

- Never tested on a physical phone, with a graphics card, with a real screen reader or with users.
- Snow on the map has not been compared with observed snowfall. The [scientific review](../../docs/ux-review/vNext/G4/REVISION-CIENTIFICA.md) (Spanish) found it defensible with conditions. The ARPEGE column is 19 km away on average (median) and up to 44 km, so the rain–snow boundary looks sharper than what is actually known.
- The page does not fetch a newer calculation by itself.
- It does not replace the console. The [quality review](../../docs/ux-review/vNext/G5/INFORME-QA.md) lists what is missing and has an English summary.

This is an experimental project. It does not replace AEMET, Protección Civil, Meteocat, SMA or Météo-France.

Terrain: produced using Copernicus WorldDEM-30 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018, provided under COPERNICUS by the European Union and ESA; all rights reserved.
