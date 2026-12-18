/* Exercise the staged route engine, then compare the deployed public files byte for byte. */
const fs = require("node:fs");
const path = require("node:path");
const crypto = require("node:crypto");
const {setTimeout: delay} = require("node:timers/promises");
const dir = path.resolve("site/pirineo");
const read = file => fs.readFileSync(path.join(dir, file));
const hash = data => crypto.createHash("sha256").update(data).digest("hex");

function verifyGrid() {
  const raw = JSON.parse(read("api/grid.json"));
  if (!raw.fields && raw.status) {
    const reason = String(raw.status).match(/HTTP Error \d{3}|TimeoutError|URLError|ValueError|RuntimeError|KeyError/);
    console.warn("::warning::Sin malla de rutas. Se desactiva la evaluación. Motivo " + (reason?.[0] || "desconocido"));
    return;
  }
  const engine = require(path.join(dir,"ruta/route_engine.js"));
  const grid = engine.createGrid(raw);
  const fields = ["temperature_2m","precipitation","wind_gusts_10m"];
  const cells = grid.nlat * grid.nlon;
  const counts = fields.map(key=>grid.fields[key].flat().filter(Number.isFinite).length);
  if (grid.times.length !== 16 || grid.stepH !== 3 || counts.includes(0)) throw Error("Malla sin horizonte o datos imprescindibles");
  const point = engine.sampleGrid(grid,42.4,1.9,grid.times[1]);
  if (point.estado !== "ok") throw Error("No se pudo muestrear el dominio oriental");
  console.log(`::notice::Rutas ${grid.modelo} · ${cells} celdas hasta ${grid.lats.at(-1)} N · ${grid.times.length} bloques · T/precipitación/racha ${counts.join("/")} de ${cells*grid.times.length} muestras por variable`);
  if (raw.norte) console.warn("::warning::La extensión norte de AROME no está disponible en este ciclo");
}

async function verifyPublic() {
  const base = "https://bionic0x.github.io/meteoportinatx/pirineo/";
  const files = ["index.html","ruta/index.html","ruta/route_engine.js","pirineo_asi.js","api/grid.json","api/core.json","api/series.json"];
  if (fs.existsSync(path.join(dir,"api/espacio.json"))) files.push("api/espacio.json");
  if (fs.existsSync(path.join(dir,"api/snapshot-manifest.json"))) files.push("api/snapshot-manifest.json","api/dem.json","api/extended.json");
  const pending = new Set(files);
  for (let attempt=0;attempt<4 && pending.size;attempt++) {
    if(attempt) await delay(10000);
    await Promise.all([...pending].map(async file=>{
      const expected=hash(read(file));
      const route=file.replace(/index\.html$/,"");
      try {
        const res=await fetch(base+route+"?build="+expected.slice(0,12),{signal:AbortSignal.timeout(12000)});
        if(res.ok && hash(Buffer.from(await res.arrayBuffer()))===expected) pending.delete(file);
      } catch { /* Retry only the unconfirmed files while the CDN updates. */ }
    }));
  }
  if(pending.size) console.warn("::warning::Pages sin confirmar para "+[...pending].join(", "));
  else console.log(`::notice::Pages verificado por SHA-256 en ${files.length} archivos públicos del Pirineo`);
}
if(process.argv.includes("--public")) verifyPublic().catch(e=>{ console.error(e);process.exitCode=1; });
else verifyGrid();
