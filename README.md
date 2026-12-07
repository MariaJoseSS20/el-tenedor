# El Tenedor — Backend MVP (Django + DRF) + PWA

API REST y Progressive Web App del punto de venta interno de **El Tenedor** (Punta Arenas): ventas/caja, inventario, roles y sincronización offline.

Documentación de consultas a IA (seguridad JWT, CORS, variables de entorno y revisión REST): **[SECURITY_PROMPTS.md](SECURITY_PROMPTS.md)**.

Informe técnico para la evaluación: **[Informe_técnico_BackEnd.pdf](Informe_técnico_BackEnd.pdf)**.

## Aplicación publicada

Vista del usuario final:

| Qué | URL |
|-----|-----|
| POS (caja) | https://el-tenedor.mrjslvsnchz.workers.dev/ |
| Pedidos del cliente | https://el-tenedor.mrjslvsnchz.workers.dev/pedir |

La página está en Cloudflare. La API está en Render.

Repositorio: https://github.com/MariaJoseSS20/el-tenedor

## Arranque local

```bash
cd el-tenedor
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python manage.py migrate
python manage.py seed_menu
python manage.py runserver 8003
```

`.venv/` no se sube a Git (está en `.gitignore`). Las claves reales van en `.env`, nunca en el repositorio. La plantilla sin secretos es `.env.example`.

Para crear cuentas de acceso en desarrollo local usa `python manage.py createsuperuser` (o `python manage.py seed_menu` con `DEBUG=True`). En producción (`DEBUG=False`), `seed_menu` no crea usuarios de demostración.

El frontend Vite proxea `/api` a `http://127.0.0.1:8003`.

Tests:

```bash
source .venv/bin/activate
python manage.py test pos
```

### Endpoints

Prefijo oficial: **`/api/v1/`**. Las mismas rutas responden también en `/api/` para la PWA ya publicada.

| Método | Ruta | Quién |
|--------|------|--------|
| POST | `/api/v1/token/` | Login JWT |
| POST | `/api/v1/token/refresh/` | Refresh JWT |
| POST | `/api/v1/registro/` | Solo admin en producción (`ALLOW_PUBLIC_REGISTRATION=False`); crea cajero + JWT |
| GET | `/api/v1/me/` | Usuario autenticado |
| GET/POST/PATCH | `/api/v1/usuarios/` | Solo admin. Cuentas del equipo (rol administrador o cajero). No se borran |
| POST | `/api/v1/usuarios/{id}/desactivar/` · `activar/` · `cambiar-clave/` | Solo admin. Una cuenta desactivada no puede entrar |
| GET | `/api/v1/carta/` | Público. Productos activos |
| GET | `/api/v1/horario-pedidos/` | Público. Si la carta acepta pedidos ahora |
| GET/PUT/PATCH | `/api/v1/horario-pedidos/config/` | Lectura: cajero y admin. Escritura: admin |
| GET | `/api/v1/zonas-delivery/publicas/` | Público |
| GET/POST/PUT/PATCH/DELETE | `/api/v1/zonas-delivery/` | Lectura: autenticados. Escritura: admin |
| POST | `/api/v1/pedidos/` | Público. Crea pedido e inicia Webpay |
| GET | `/api/v1/pedidos/` | Cajero y admin. Pedidos pagados |
| POST | `/api/v1/pedidos/{id}/recibir/` | Cajero y admin |
| GET/POST | `/api/v1/pedidos/retorno/` | Retorno de Webpay |
| POST | `/api/v1/clientes/registro/` · `ingresar/` · `salir/` | Público. Cuentas de clientes de la página de pedidos (no son usuarios del POS) |
| GET/PATCH/DELETE | `/api/v1/clientes/yo/` | Cliente con sesión. Sus datos; DELETE borra la cuenta (pide la contraseña) |
| GET | `/api/v1/clientes/pedidos/` | Cliente con sesión. Sus pedidos con el estado de cada uno |
| POST | `/api/v1/clientes/recuperar/` · `restablecer/` | Público. Correo con enlace de un solo uso (60 min) para cambiar la contraseña |
| GET/POST/PUT/PATCH/DELETE | `/api/v1/productos/` | Lectura: autenticados. Escritura: admin. Paginado |
| GET/POST/PUT/PATCH/DELETE | `/api/v1/inventario/` | Lectura: autenticados. Escritura: admin. Paginado |
| GET/POST | `/api/v1/ventas/` | Cajero y admin. Listado paginado |
| PUT/PATCH | `/api/v1/ventas/{id}/` | Anular con `{"estado":"anulada"}`. Solo admin |
| DELETE | `/api/v1/ventas/{id}/` | Responde 405. La venta no se borra |
| POST | `/api/v1/sync-ventas/` | Cajero y admin. Lote offline |
| GET/POST | `/api/v1/egresos/` | Cajero y admin. Salidas de efectivo; se descuentan de la caja. Cajero ve los propios. Filtro `?fecha=` |
| PATCH | `/api/v1/egresos/{id}/` | Anular con `{"estado":"anulado"}`. Solo admin |
| GET | `/api/v1/egresos/efectivo-disponible/?fecha=YYYY-MM-DD` | Cajero y admin. Efectivo de ventas − egresos |
| GET/POST | `/api/v1/gastos/` | Cajero y admin. Costos y gastos que **no** afectan la caja. Cajero ve los propios. Filtros `?desde=&hasta=&tipo=&categoria=&medio_pago=` |
| PATCH | `/api/v1/gastos/{id}/` | Anular con `{"estado":"anulado"}`. Solo admin |
| GET | `/api/v1/gastos/resumen/?desde=YYYY-MM-DD&hasta=YYYY-MM-DD` | Solo admin. Ventas, costos, gastos y resultado del período (día, semana, mes o rango) |
| GET | `/api/v1/gastos/resumen-semanal/?fecha=YYYY-MM-DD` | Solo admin. Atajo de la semana (lunes a domingo) |
| GET/POST | `/api/v1/caja-diaria/` | Solo admin. Listado paginado |
| GET | `/api/v1/caja-diaria/preview/` | Solo admin |
| GET | `/api/v1/reportes/diario/?fecha=YYYY-MM-DD` | Solo admin |

## 2. Frontend PWA

En otra terminal:

```bash
cd el-tenedor/frontend
npm install
npm run dev
```

Abre http://127.0.0.1:5180/

Vite hace proxy de `/api` → `http://127.0.0.1:8003`.

### Offline

- Sin internet, al cobrar se guarda la venta en **IndexedDB**.
- Al recuperar señal (o con el botón **Sincronizar**), se envía el lote a `/api/sync-ventas/`.
