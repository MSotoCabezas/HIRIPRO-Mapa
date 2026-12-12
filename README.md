# Dashboard HIRI PRO 44 en vivo

**🔗 Ver el dashboard:** https://msotocabezas.github.io/HIRIPRO-Mapa/

Página estática que muestra minuto a minuto las mediciones del equipo HIRI PRO 44. **No usa servidor ni
base de datos**: el navegador lee directo la hoja de Google «HIRI PRO 44 - Mediciones» (la copia que el
equipo manda cada minuto) y se refresca sola cada 60 s.

Muestra:
- PM2.5, PM10 y PM1 (media y mediana del minuto), con la categoría BUENA/REGULAR/MALA/MUY MALA de la pantalla del equipo.
- Temperatura y humedad (SHT31), señal (CSQ), satélites y batería.
- Estado: En línea / Atrasado (>3 min sin datos) / Inactivo (>2 h).
- Mapa con la posición GPS y el recorrido (sin fix: última posición válida o el laboratorio).
- Gráficos de 3 h, 24 h, 3 días y 7 días; los cortes de datos se ven como huecos.

---

## Configuración

Todo está al inicio del `<script>` de `sitio/index.html`, en el bloque `CONFIGURACIÓN`.

### Hoja de cada mes (importante)

Desde enero 2027 el script de la hoja crea **un archivo por mes**. Al empezar un mes hay que agregar su ID
(está en la URL del archivo: `docs.google.com/spreadsheets/d/<ID>/edit`):

```js
const HOJAS = {
  "2026-12": "1UkMZR-fa1tvm1yXvDQWCZFLMsyE575j6MraSK2qdVmA",
  "2027-01": "<ID del archivo HIRI PRO 44 - Mediciones 2027-01>",
};
```

Cada archivo debe estar compartido como **"Cualquier persona con el enlace: Lector"**.
Si falta el mes actual, el dashboard muestra un aviso amarillo.

### Otros ajustes

| Constante | Qué hace |
|---|---|
| `UBICACION_LAB` | Dónde se muestra el equipo si nunca tuvo fix de GPS. |
| `MIN_ACTIVO` / `HORAS_INACTIVO` | Umbrales de "Atrasado" e "Inactivo". |
| `REFRESCO_MS` | Cada cuánto se consulta la hoja (60 s). |

Para editar: en github.com abre `sitio/index.html` → lápiz → cambia → **Commit changes**. Se publica solo
en ~1 minuto (pestaña Actions).

---

## Estructura

```
├── .github/workflows/actualizar.yml   ← publica sitio/ en GitHub Pages al hacer commit
├── sitio/
│   ├── index.html                     ← el dashboard
│   └── envivo/index.html              ← redirige al dashboard (link antiguo)
└── README.md
```
