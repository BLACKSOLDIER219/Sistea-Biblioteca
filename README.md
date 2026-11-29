# Biblioteca

Aplicación Flask para administrar libros y préstamos con MySQL Server 8.4. Usa la base existente `bibliotecapt` y no crea ni modifica tablas al iniciar.

## Ejecutar en VS Code

- Presiona **F5** y elige **Biblioteca API (F5)**.
- O usa **Terminal → Run Task → Biblioteca: iniciar API**.
- Abre `http://127.0.0.1:5001/` para usar el probador de la API.
- Abre `http://127.0.0.1:5001/libros` para gestionar el catálogo.
- Usa **Registrar**, **Buscar** y **Préstamos** desde la barra de navegación.
- La clave de MySQL se guarda en `.env`, que está excluido en `.gitignore`.
- Detén el servidor con **Ctrl+C** en la terminal.

El probador de la portada permite seleccionar método, ruta y cuerpo JSON. La interfaz del catálogo permite registrar, buscar, modificar y eliminar libros. La página de préstamos registra entregas, reduce el stock y lo restaura al marcar una devolución.

Para usar préstamos, la base existente debe incluir la tabla `prestamos` con `id`, `libro_id`, `estudiante`, `fecha_prestamo`, `estado` y `fecha_devolucion`, como en el repositorio de referencia. La aplicación no crea ni cambia esa tabla.

## Rutas REST

- `GET /api/libros` — lista libros con paginación.
- `GET /api/libros/<id>` — consulta un libro.
- `POST /api/libros` — crea un libro con `titulo`, `autor` y `stock`.
- `PUT /api/libros/<id>` — reemplaza los datos del libro.
- `PATCH /api/libros/<id>` — actualiza algunos campos.
- `DELETE /api/libros/<id>` — elimina el libro indicado.
- `GET /api/libros/buscar?q=texto` — busca por título o autor.
- `GET /api/estadisticas` — devuelve el resumen del catálogo.
- `GET /api/prestamos` — lista préstamos.
- `POST /api/prestamos` — registra un préstamo y descuenta una unidad del stock.
- `PATCH /api/prestamos/<id>` — registra una devolución y repone una unidad.
- `GET /api/health` — comprueba la conexión con MySQL.
- `GET /api` — muestra un resumen de la API.

## Páginas

- `/` — probador de la API.
- `/libros` y `/biblioteca` — catálogo.
- `/registrar-libro` — alta de libros.
- `/buscar-libro` — búsqueda por título, autor o ID.
- `/modificar-libro/<id>` — edición de libros.
- `/prestamos` — registro y devolución de préstamos.

## Acceso seguro y Thunder Client

- La clave de acceso se guarda en .env como BIBLIOTECA_ACCESS_TOKEN y no debe compartirse ni subirse al repositorio.
- En Thunder Client usa http://127.0.0.1:5001 y agrega el encabezado X-API-Key con el valor de BIBLIOTECA_ACCESS_TOKEN.
- GET /api permite comprobar la autenticación sin modificar datos. Sin clave, la API responde 401.
- La interfaz web usa una sesión segura y protección CSRF para solicitudes que crean, editan o eliminan datos.
