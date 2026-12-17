# Dirección A · «Mesa de trabajo: el mapa como eje» (G1, issue #143, épica #77)

**Estado:** propuesta para decisión del titular. Ningún agente decide por él. **Rol aplicado:** `design-ux-architect` (estructura, estado, accesibilidad) con `design-ui-designer` (acabado visual).
**Maqueta:** [`direccion-A-mesa-de-trabajo.html`](direccion-A-mesa-de-trabajo.html), estática, con datos **SINTÉTICOS** etiquetados. No es una previsión.
**Marcado:** OBSERVADO = comprobado en los documentos citados; SUPUESTO = hipótesis sin datos de usuarios; UNKNOWN = no se sabe.

## 1. Principio

El mapa ocupa toda la pantalla y es la única superficie de trabajo. Todo lo demás (territorio, capas, hora, inspector, corte) son controles que **leen y escriben el mismo `EstadoVisual`** (`../CONTRATO-ESTADO-VISUAL.md` §1). Las siete vistas no son páginas: son siete **ajustes predefinidos** de capas, nivel y panel sobre el mismo mapa. Seleccionar un punto, una hora y un nivel se conserva al cambiar de vista (CE-01).

Es la lectura de un **analista**: «dónde, cuándo, de qué naturaleza es esto y cuánto confío». No es una pantalla de respuesta rápida.

## 2. A quién sirve (SUPUESTO: sin datos de usuarios reales)

- **Sirve bien:** quien contrasta modelo, observación y relieve (nivólogo aficionado, meteorólogo de afición, el propio titular, revisores forenses).
- **Sirve peor:** quien solo quiere saber «¿puedo salir hoy?» en 10 segundos, y quien usa solo el móvil con prisa. Para ellos la dirección A necesita una capa de respuesta encima (ver §12).

## 3. Arquitectura de información

```
Cabecera: marca · selector de territorio · idioma · sello de maqueta/estado del ciclo
Pestañas de vista:  Ahora | Previsión | Atmósfera | Terreno | Nieve | Forense | SEPI
┌─────────────────────────────────────────┬──────────────────┐
│                                         │ Capas (con sello │
│        MAPA a pantalla completa         │  de naturaleza)  │
│  (curvas de nivel, zonas, estaciones)   │ Inspector punto  │
│                                         │  y corte A–B     │
│                                         │ Leyenda          │
└─────────────────────────────────────────┴──────────────────┘
Línea de tiempo inferior única: observado | ahora | pronóstico, huecos visibles
```

- **Territorio** (`portinatx` | `pirineo`): cambiarlo reinicia foco, capas y corte; conserva la hora si existe (contrato §1).
- **Capas:** cada una muestra su sello de naturaleza, su eje temporal y su edad. Sin dato a la hora válida: «sin dato a esta hora» + hora más próxima + minutos de distancia (contrato §3.1).
- **Línea de tiempo:** una sola, bajo el mapa. Tramo observado sólido, pronóstico discontinuo, marca «ahora», huecos con trama.
- **Inspector:** punto (`foco`) y corte (`corte`); siempre dice naturaleza, hora válida, modelo y ejecución.
- **Aviso oficial:** bloque propio, nunca mezclado con el diagnóstico; en el mapa, marco grueso con organismo, nivel y zona.

Esto ataca IA-03 (duplicación de avisos, puntos y modelo en tres vistas) del plan consolidado, porque hay un solo lugar para cada cosa.

## 4. Las siete vistas

| Vista | Capas por defecto | Naturalezas dominantes | Qué responde | Nivel |
|---|---|---|---|---|
| **Ahora** | Aviso oficial, observaciones recientes, radar/rayos si existen | oficial, observado, diagnóstico | ¿Qué está pasando y qué dice el organismo oficial? | superficie |
| **Previsión** | Campos del modelo, series del punto, comparación de ejecuciones | pronóstico, interpolado | ¿Qué prevé el modelo a la hora H y con qué ejecución? | superficie/presión |
| **Atmósfera** | Viento y temperatura por nivel, perfil y corte vertical A–B | pronóstico, observado (sondeos si hay), diagnóstico | ¿Cómo es la columna sobre el punto? | presión (p. ej. 700 hPa) |
| **Terreno** | Relieve, pendiente, orientación, cuencas (sin rutas ni órdenes) | observado (relieve), diagnóstico | ¿Cómo condiciona el terreno lo que se ve? | altura |
| **Nieve** | Cota de nieve y de 0 °C, acumulado, nieve en suelo | pronóstico, observado, diagnóstico | ¿Dónde nieva y dónde hay nieve de verdad? | altura |
| **Forense** | Repetición de un episodio pasado, comparación diagnóstico-observación | observado, diagnóstico, escenario | ¿Qué se vio y qué acertó el diagnóstico? No altera avisos oficiales | superficie/presión |
| **SEPI** | Sistema experimental propio (índices, calibración) | diagnóstico, escenario | ¿Qué dice el sistema propio y cuánto vale? | superficie |

La maqueta dibuja solo **Ahora** (+ leyenda, inspector, estados y línea de tiempo). Las otras seis son pestañas sin contenido: lo que se muestra de ellas aquí es arquitectura, no diseño verificado. «SEPI» se lista tal como la nombra el encargo; su definición funcional queda por confirmar (UNKNOWN en este documento).

## 5. Cómo se codifica cada naturaleza sin depender del color

Cada naturaleza combina **tres canales no cromáticos** (forma, trazo/trama y texto) y deja el color como refuerzo. Coherente con las «voces» de `../../03-identidad-y-grafica.md` (observado = sólido; modelo = discontinuo; UNKNOWN = trama) y con la tabla de tokens de `../../02-ui-sistema-visual.md` §4.

| Naturaleza | Forma del sello | Trazo / trama en mapa y línea de tiempo | Texto obligatorio |
|---|---|---|---|
| `aviso_oficial` | Cuadrado de borde muy grueso (4 px) | Marco grueso con filete interior; bloque aparte | «AVISO OFICIAL» + organismo, nivel, zona |
| `observado` | Círculo relleno | Línea continua; estaciones con círculo relleno | «OBSERVADO» + hora y antigüedad |
| `pronostico` | Cuadrado de trazo discontinuo | Borde discontinuo y trama de puntos; celda de borde discontinuo | «PRONÓSTICO» + modelo y ejecución |
| `interpolado` | Círculo punteado | Borde punteado | «INTERPOLADO»; nunca entre observado y pronóstico |
| `diagnostico` | Paralelogramo, trazo raya-punto | Rayado diagonal fino amarillento discontinuo | «DIAGNÓSTICO experimental» |
| `escenario` | Borde doble y rayado cruzado | Borde doble | «ESCENARIO esquemático, no es previsión»; sin hora real |
| `desconocido` | Cuadrado con «?» | **Trama 45° gris** (`#4d5b5d`/`#34403f`) + rótulo | «UNKNOWN · desconocido», nunca 0 ni cielo despejado |

Reglas adicionales:
1. El nombre accesible repite siempre la naturaleza en texto (`aria-valuetext` de la línea de tiempo, `aria-label` de cada sello).
2. Se verifica en escala de grises y con deuteranopía (el plan registra amarillo/naranja casi indistinguibles, ΔE 11,5): el naranja del aviso oficial no es el único portador de «oficial».
3. El UNKNOWN **nunca** usa el amarillo (reservado a aviso) ni el blanco (reservado a nieve).
4. **Observado→pronóstico** es un corte visible en la línea de tiempo, no un fundido (contrato §3.5).
5. La advección de ecos se rotula `diagnostico`, no `pronostico` (contrato §3.6).

## 6. Estados vacío, viejo y error

| Estado | Qué se ve | Qué no se hace |
|---|---|---|
| **Vacío** (sin capa activa o sin territorio cargado) | Mapa base con relieve y mensaje «elija una capa»; el mapa base se rotula como no diagnóstico | No se pinta un fondo «tranquilo» que pueda leerse como calma |
| **Dato viejo** | El dato sigue visible con trama «antigua» y «hace 3 h 10 min»; el umbral se declara | No se oculta, no se da por vigente, no se pinta como 0 (PX-10 del plan: hoy 3 de 5 perfiles salen «Datos antiguos») |
| **Hueco en la capa a la hora válida** | Celda con trama en la línea de tiempo; «Sin dato a esta hora. Más próxima: 13:00, a 60 min» | Salto silencioso a la hora más cercana (CE-02); relleno de fotogramas ausentes (CE-03) |
| **Todo UNKNOWN** (fixture F2) | Todas las vistas dicen «Desconocido (UNKNOWN)» con trama | Pintar calma (CE-09) |
| **Error de carga** | Banner con `role="alert"`, qué falló y botón «Reintentar»; lo último válido sigue visible y rotulado «viejo» | «Esperando datos…» eterno (UI-03 del plan) |
| **Generaciones mezcladas** (F7) | Se usa una sola y se indica cuál | Mezclarlas (CE-10) |

## 7. Móvil: 390 px y 320 px (SUPUESTO: no probado en dispositivo físico)

La dirección A es la que **peor** se adapta al móvil por su propia naturaleza: un mapa más dos paneles y una línea de tiempo no caben a la vez.

**390 px:**
- Mapa en el 50–55 % superior de la altura; capas, inspector y leyenda pasan a **acordeones bajo el mapa** (la maqueta lo hace con `<details>` a ≤ 820 px).
- Las pestañas de vista se desplazan en horizontal con foco visible; la activa queda centrada. Evitar repetir el desborde de 5 de 12 pestañas del plan (UI-02): aquí el desplazamiento es intencionado y accesible, no un desborde.
- Línea de tiempo anclada abajo; controles ≥ 44 px (`--tap-min`).
- Gestos: arrastrar y pellizcar en el mapa tienen alternativa con botones (`+`, `−`, rumbo) y con el inspector por búsqueda.

**320 px:**
- Etiquetas de celda de tiempo reducidas a la hora sin «:00»; sellos de naturaleza pueden partirse en dos líneas (la maqueta lo permite a ≤ 360 px).
- Una sola columna, sin scroll horizontal (criterio: `scrollWidth ≤ clientWidth`).
- El corte A–B y el perfil pasan a vista independiente de pantalla completa (no caben junto al mapa).
- Texto base ≥ 13 px efectivos; no se baja de ahí. En un mapa con rótulos incrustados en SVG, el tamaño efectivo escala con el lienzo y a 320 px podría quedar bajo el mínimo (UNKNOWN: no medido); los rótulos críticos deberían ser HTML, no SVG.

## 8. Accesibilidad: teclado y lector de pantalla

**OBSERVADO en la maqueta; SUPUESTO en el producto real, nada probado con lector real.**
- Enlace «Saltar al mapa»; orden de foco: cabecera → pestañas → capas → inspector → línea de tiempo.
- Línea de tiempo con `role="slider"`, `← →` por paso, `espacio` pausa/reproducir, `aria-valuetext` que anuncia **hora, zona horaria y naturaleza** (CE-12). El texto vivo (`aria-live="polite"`) se actualiza al cambiar de paso.
- El mapa es un lienzo: **no puede ser el único medio**. Cada elemento del mapa debe tener equivalente textual: lista de estaciones, zonas y avisos accesible por teclado y resumen de la capa («Zona UNKNOWN al sureste, 25 % del área»). La maqueta solo aporta un `title` descriptivo; el equivalente completo es trabajo pendiente y es el mayor riesgo de esta dirección para lector de pantalla.
- Movimiento reducido: sin reproducción automática (la maqueta ya lo respeta) ni transiciones (CE-06).
- Foco visible de 3 px; objetivos ≥ 44 px; contraste de texto ≥ 7:1 para los grises (token `--mp-muted`).
- No hay `forced-colors` probado (el plan lo lista como no cubierto); las tramas se apoyan en bordes y texto para sobrevivir.

## 9. Pros

1. **Un único estado** para todo: es la expresión más literal del contrato de estado visual; seleccionar una vez, ver en todas partes.
2. El mapa como eje es fiel a lo que el proyecto ya tiene (mapa propio offline, relieve) y explota el 3D/2D/perfil de los equipos C, D y E.
3. Acaba con la duplicación de avisos, puntos y modelo entre vistas (IA-03).
4. La línea de tiempo única fuerza a declarar naturaleza, edad y huecos en todo momento.
5. Escala por capas: añadir una capa es declarar naturaleza + eje + fuente, sin crear página.

## 10. Contras y riesgos HONESTOS

1. **Alta densidad y curva de aprendizaje.** Siete vistas + capas + inspector + línea de tiempo es mucho para un público general. SUPUESTO: no validado con usuarios.
2. **Móvil forzado.** Es la dirección con mayor riesgo en 390/320 px (§7). Un mapa a pantalla completa con paneles obliga a modos y acordeones; el uso móvil probable en montaña (pleno sol, guantes, cobertura mala) es el peor caso. SUPUESTO.
3. **Accesibilidad del mapa.** Un lienzo de mapa es difícil de hacer legible por lector de pantalla; exige un equivalente textual completo, que cuesta tanto como el mapa.
4. **Riesgo de lectura como autoridad.** Un mapa pintado con capas y colores *parece* un sistema operativo. Si una zona diagnóstica ocupa el mapa y el aviso oficial es un recuadro, el ojo puede dar más peso a lo propio. Mitigación: el aviso oficial va con el marco más grueso, pero esto **no está probado** y debe verificarse con personas.
5. **Rendimiento y carga.** Muchas capas simultáneas con una sola generación pueden penalizar dispositivos modestos (UNKNOWN: no medido).
6. **«Pantalla de respuesta» sigue sin existir** (IA-02, P0 del plan). La dirección A no la resuelve; la sustituye por una consola potente.
7. **Superficie de error nueva:** sincronizar mapa, tiempo e inspector exige el almacén de estado de F; si falla, los tres divergen y se rompe el valor de la dirección.
8. **SEPI y Forense** no tienen todavía contenido definido en este documento; su diseño es inventado como estructura, no validado.

## 11. Coste estimado

| Parte | Esfuerzo | Nota |
|---|---|---|
| Almacén `EstadoVisual` y serialización (equipo F) | M | Ya contratado; es prerrequisito |
| Cabecera, pestañas, selector de territorio, tokens | S–M | Reaprovecha `--mp-*` del informe 02 |
| Mapa con capas y sellos de naturaleza | M–L | Depende de cuántas capas ya existan con naturaleza declarada |
| Línea de tiempo única con huecos y teclado | M | Contrato §3–4 |
| Inspector de punto y corte (compartido 2D/3D) | M | |
| Equivalente textual accesible del mapa | M–L | El mayor coste oculto |
| Seis vistas restantes (contenido) | L | Cada una es un ajuste predefinido, pero requiere diseño propio |
| **Total de la dirección** | **L** | Sin contar pruebas con usuarios reales |

## 12. Qué NO resuelve

- La **pantalla de respuesta** («¿puedo salir hoy?») para no expertos; haría falta una capa «Hoy» encima.
- El perfil de **propietario pirenaico** (PX-02) y la traducción ES/CA, glosario y lenguaje llano; solo garantiza ES/EN y términos con explicación en el inspector.
- El **filtrado por zona** de los avisos y su vigencia (PX-03, IA-08): eso es de datos, no de diseño.
- La **comprensión por usuarios reales:** no existen datos; todo lo de comprensión es SUPUESTO.
- **Rutas y navegación:** no se diseñan ni se sugieren; queda fuera de alcance por regla del proyecto (sin órdenes de evacuación ni de navegación). El GPX seguiría siendo local y fuera del estado.
- Probar con lector de pantalla real, dispositivo físico y `forced-colors`: no cubierto.

## 13. Reglas del proyecto respetadas

Proyecto experimental, nunca presentado como aviso oficial. Aviso oficial, observado, pronóstico, diagnóstico, escenario y UNKNOWN se distinguen por forma, trazo/trama y texto. UNKNOWN no es cero. Bilingüe ES/EN en la maqueta (cambio con el botón «ES | EN»). Todos los valores de la maqueta están etiquetados SINTÉTICO/ficticio; no se inventan cifras de usuarios.
