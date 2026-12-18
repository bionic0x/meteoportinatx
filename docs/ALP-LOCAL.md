# ALP local · primera integración P0

El servidor local expone `/pirineo/alp/` y cuatro recursos de un paquete
ALP previamente restaurado con `scripts/alp_release.py`. No es una publicación
operativa ni una regeneración científica. RC4, H10 y los partes de esquí
siguen siendo contratos separados.

## Instalar una semilla histórica verificada (macOS/Linux)

Desde la raíz del repositorio:

```bash
seed=$(mktemp -d)
python3 scripts/alp_seed_preserve.py fetch --repo bionic0x/meteoportinatx --run-id 50038750223 --name alp-portable-preview --path "$seed"
dest=$(PYTHONPATH=src python3 -c 'import pirineo; print(pirineo.HOME / "alp-preview")')
python3 scripts/alp_release.py "$seed/ALP-preview.zip" --sha256 "$(cat "$seed/ALP-preview.sha256")" --out "$dest"
```

La semilla se verifica contra el manifiesto versionado; la restauración
verifica linaje y semántica. Si ya existe el destino, no se sobrescribe.
Para un RC3 posterior, restaurar su ZIP y SHA-256 verificados en el mismo
destino después de archivar el anterior manualmente. El recibo y los cinco
ficheros deben permanecer juntos. No instalar archivos de terceros no
confiables: el paquete incluye código de interfaz.

Arrancar `python3 src/nowcast.py serve --port 8787 --open` y abrir
http://localhost:8787/pirineo/alp/ o el enlace ALP Intelligence en Pirineo.
Sin paquete se muestra UNKNOWN; sin recurso o con hash inválido se devuelve
503. El servidor no publica el recibo, las capturas privadas ni el almacén
Drive. La navegación solo muestra el enlace en loopback. Las fechas y la
naturaleza experimental del paquete se mantienen: 240 muestras no son
240 horas futuras vigentes si el paquete es histórico.

## Pendiente
- Integrar RC4 con datos congelados y QC; actualizar RC3 desde archivo privado
  mediante importación explícita, sin publicar Drive.
- Integrar H10 y calendario con evidencia y costes fechados.
- Automatizar partes autorizados y auditar cobertura territorial.
- Verificar paridad de contratos en Pages/Render, sin copiar datos privados.
