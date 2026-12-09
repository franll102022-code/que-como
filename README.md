# Qué como

App web para decidir qué cocinar: armá la semana con calorías, precio por comida y lista de compras, o tocá lo que tenés en casa. No usa IA: los menús salen de 28 recetas y una tabla nutricional. Los precios se actualizan solos cada 3 días desde Precios Claros (Secretaría de Comercio).

## Subirla a internet (gratis, unos 10 minutos)

1. Entrá a github.com → botón **New** (repositorio nuevo). Nombre: `que-como`. Dejalo **Public**. Creá el repositorio.
2. En la página del repositorio vacío tocá **uploading an existing file**. Arrastrá TODO el contenido de esta carpeta, incluida la carpeta oculta `.github`. Si tu navegador no deja arrastrar carpetas ocultas, subí a mano el archivo `.github/workflows/precios.yml` con **Add file → Create new file** (escribí `.github/workflows/precios.yml` como nombre y pegá el contenido).
3. Tocá **Commit changes**.
4. **Settings → Pages**: en "Branch" elegí `main` y carpeta `/ (root)`. Guardá. En un minuto la app queda en `https://TU-USUARIO.github.io/que-como/`.
5. **Settings → Actions → General → Workflow permissions**: elegí **Read and write permissions** y guardá.
6. Pestaña **Actions → Actualizar precios → Run workflow**. Tarda unos minutos.
   - Si termina en verde: abrí `data/precios.json`; debería decir `"origen": "precios_claros"`. La app ya muestra precios reales.
   - Si termina en rojo: entrá a la corrida, copiá el mensaje que dice `ERROR:` y mandáselo a Claude. Es normal que la primera vez haga falta un ajuste, porque el formato del archivo de Precios Claros no pude verificarlo desde mi entorno.

Después corre solo cada 3 días. Si falla, la app sigue con los precios anteriores y avisa cuando tienen más de 3 días.

## Qué hay en cada archivo
- `index.html` y `engine.js`: la app y el motor de menús.
- `data/ingredientes.json`: ingredientes, calorías y reglas para encontrarlos en Precios Claros.
- `data/recetas.json`: las recetas (gramos por persona).
- `data/precios.json`: precios (lo reescribe el programa).
- `scripts/actualizar_precios.py`: baja los precios. Zona por defecto: CABA y Buenos Aires. Para cambiarla, variable `PROVINCIAS` (ej. `AR-C,AR-B,AR-S`).
- `tests/`: pruebas (`python3 tests/test_precios.py` y `node tests/test_motor.js`).

## Probarla en tu compu
`python3 -m http.server` dentro de la carpeta y abrir http://localhost:8000
