# Mapa Red HIRIPRO

Mapa interactivo de la red de sensores HIRIPRO (PM2.5). Se actualiza **solo cada hora** vía GitHub Actions y se publica en GitHub Pages.

**🔗 Ver el mapa:** https://msotocabezas.github.io/HIRIPRO-Mapa/

---

## ¿Cómo funciona?

No hay que hacer nada. Cada hora, GitHub ejecuta automáticamente un script que:

1. Descarga los datos recientes de la API de CMASCCP (solo los equipos del experimento activo).
2. Genera un mapa HTML con los sensores, su estado (activo/inactivo) y un gráfico de PM2.5.
3. Publica el mapa en la página de GitHub Pages.

El sello "Actualizado: ... (hora Chile)" abajo a la derecha del mapa confirma cuándo fue la última actualización.

---

## Guía de cambios comunes

Todos los cambios se hacen editando **un solo archivo**: `pipeline/actualizar.py`.

Para editarlo: entra al repo en github.com → carpeta `pipeline` → `actualizar.py` → icono del **lápiz** (arriba a la derecha) → haz el cambio → botón **Commit changes**. El mapa se actualiza solo en la siguiente corrida (máximo 1 hora, o fuerza la actualización desde la pestaña Actions → Run workflow).

### Agregar un equipo nuevo al experimento

Busca esta línea al inicio del archivo:

```python
EQUIPOS_TEST = ["HIRIPRO-14", "HIRIPRO-15", "HIRIPRO-17", "HIRIPRO-18",
                "HIRIPRO-19", "HIRIPRO-21", "HIRIPRO-16", "HIRIPRO-25"]
```

Agrega el equipo nuevo al final de la lista, entre comillas y con coma:

```python
EQUIPOS_TEST = ["HIRIPRO-14", "HIRIPRO-15", "HIRIPRO-17", "HIRIPRO-18",
                "HIRIPRO-19", "HIRIPRO-21", "HIRIPRO-16", "HIRIPRO-25",
                "HIRIPRO-30"]
```

### Sacar un equipo del experimento

Borra su nombre de la lista `EQUIPOS_TEST` (no olvides borrar la coma que quede sobrando).

### Cambiar la fecha de inicio del experimento

Busca:

```python
FECHA_DESDE_EXPERIMENTO = pd.Timestamp("2026-06-26 09:00:00")
```

Cambia la fecha entre comillas. Formato: `"AAAA-MM-DD HH:MM:SS"`.

### Iniciar un experimento nuevo (reemplazar el actual)

Cambia estas tres líneas:

```python
TEST_ID = "test_2026_06"                                          # nombre del test
EQUIPOS_TEST = ["HIRIPRO-14", "HIRIPRO-15", ...]                  # equipos del nuevo test
FECHA_DESDE_EXPERIMENTO = pd.Timestamp("2026-06-26 09:00:00")     # fecha de inicio
```

### El equipo de referencia para coordenadas (HIRIPRO-11)

Si un equipo no tiene coordenadas GPS en sus datos, el mapa le asigna la ubicación de HIRIPRO-11 (laboratorio UTalca) como placeholder. Si el equipo de referencia cambia, edita:

```python
EQUIPO_REFERENCIA_LABORATORIO = "HIRIPRO-11"
```

### Cambiar el umbral de inactividad

Un sensor aparece en rojo ("Inactivo") si lleva más de 2 horas sin transmitir. Para cambiar ese umbral:

```python
UMBRAL_HORAS_INACTIVO = 2
```

### Subir el número máximo de equipos HIRIPRO

Si se arman equipos con número mayor a 44, hay que subir este valor en `pipeline/actualizar.py` para que la descarga los incluya al buscar coordenadas de referencia. Esto solo afecta al equipo de referencia de laboratorio; los equipos del test se controlan con `EQUIPOS_TEST`.

---

## Forzar una actualización manual

Pestaña **Actions** → "Actualizar dashboard HIRIPRO" → botón **Run workflow** → **Run workflow**. Tarda ~3-4 minutos.

---

## Estructura del repositorio

```
hiripro-dashboard/
├── .github/workflows/
│   └── actualizar.yml        ← programa la actualización cada hora
├── pipeline/
│   └── actualizar.py         ← script que descarga, procesa y genera el mapa
├── .gitignore
└── README.md                 ← este archivo
```

El mapa generado (`public/index.html`) no está en el repositorio: lo crea el workflow en cada corrida y lo publica directamente en GitHub Pages.
