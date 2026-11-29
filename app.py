import os
import hmac
import secrets
from pathlib import Path
from datetime import timedelta

from dotenv import load_dotenv
from flask import (
    Flask, request, jsonify, render_template,
    redirect, url_for, session
)
from flask_mysqldb import MySQL


# ==========================================================
# 1. CONFIGURACION
# Compatible con el .env.example del licenciado
# ==========================================================

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

app = Flask(__name__)
SECRET_KEY = os.getenv("FLASK_SECRET_KEY", "").strip()
ACCESS_TOKEN = os.getenv("BIBLIOTECA_ACCESS_TOKEN", "").strip()

if not SECRET_KEY:
    SECRET_KEY = secrets.token_urlsafe(32)
    print("ADVERTENCIA: FLASK_SECRET_KEY no esta configurada.")

app.config["SECRET_KEY"] = SECRET_KEY
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Strict"
app.config["SESSION_COOKIE_SECURE"] = (
    os.getenv("COOKIE_SECURE", "false").lower() == "true"
)
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(hours=8)
app.config["MAX_CONTENT_LENGTH"] = 1024 * 1024

# Variables del repositorio del licenciado:
# DB_HOST, DB_USER, DB_PASSWORD y DB_NAME.
# Se conservan tambien las variables MYSQL_* de tu version.
app.config.update(
    MYSQL_HOST=os.getenv("DB_HOST", os.getenv("MYSQL_HOST", "127.0.0.1")),
    MYSQL_USER=os.getenv("DB_USER", os.getenv("MYSQL_USER", "root")),
    MYSQL_PASSWORD=os.getenv(
        "DB_PASSWORD", os.getenv("MYSQL_PASSWORD", "")
    ),
    MYSQL_DB=os.getenv("DB_NAME", os.getenv("MYSQL_DB", "bibliotecapt")),
    MYSQL_PORT=int(os.getenv("MYSQL_PORT", "3307")),
    MYSQL_CURSORCLASS="DictCursor"
)
mysql = MySQL(app)


# ==========================================================
# 2. FUNCIONES AUXILIARES
# ==========================================================

def respuesta_error(mensaje, codigo):
    return jsonify({"exito": False, "mensaje": mensaje}), codigo


def token_configurado():
    return len(ACCESS_TOKEN) >= 32


def token_valido(token):
    if not isinstance(token, str) or not token_configurado():
        return False

    return hmac.compare_digest(
        token.encode("utf-8"),
        ACCESS_TOKEN.encode("utf-8")
    )


def obtener_token():
    autorizacion = request.headers.get("Authorization", "")

    if autorizacion.startswith("Bearer "):
        return autorizacion[7:].strip()

    return request.headers.get("X-API-Key", "").strip()

def obtener_json():
    if not request.is_json:
        return None
    return request.get_json(silent=True)


def validar_entero(valor, minimo=0):
    # Evita aceptar valores como 2.5 o cadenas vacias.
    if isinstance(valor, bool):
        return None

    try:
        numero = int(valor)
    except (ValueError, TypeError):
        return None

    if isinstance(valor, float) and not valor.is_integer():
        return None

    if isinstance(valor, str) and valor.strip() != str(numero):
        return None

    if numero < minimo:
        return None

    return numero

def obtener_libro(cursor, libro_id):
    cursor.execute(
        """
        SELECT id, titulo, autor, stock
        FROM libros
        WHERE id = %s
        """,
        (libro_id,)
    )
    return cursor.fetchone()


def cerrar_cursor(cursor):
    if cursor is not None:
        cursor.close()

# ==========================================================
# 3. AUTENTICACION Y PROTECCION
# ==========================================================

@app.before_request
def proteger_rutas():
    if request.endpoint in ("login", "static"):
        return None

    if request.path == "/api" or request.path.startswith("/api/"):
        if not token_configurado():
            return respuesta_error(
                "El token de acceso no esta configurado.", 503
            )

        if token_valido(obtener_token()):
            return None

        if session.get("autenticado"):
            return None

        return respuesta_error(
            "No autorizado. Envia un token Bearer valido.", 401
        )

    if not session.get("autenticado"):
        return redirect(url_for("login"))


# ==========================================================
# 4. LOGIN Y CIERRE DE SESION
# ==========================================================

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        return render_template("login.html")

    if not token_configurado():
        return respuesta_error(
            "El token de acceso no esta configurado.", 503
        )

    datos = obtener_json()

    if datos is None:
        token = request.form.get("token", "").strip()
    elif isinstance(datos, dict):
        token = str(datos.get("token", "")).strip()
    else:
        token = ""

    if not token_valido(token):
        if request.is_json:
            return respuesta_error("Token incorrecto.", 401)
        return render_template(
            "login.html", error="Token incorrecto."
        ), 401

    session.clear()
    session.permanent = True
    session["autenticado"] = True

    if request.is_json:
        return jsonify({
            "exito": True,
            "mensaje": "Sesion iniciada correctamente."
        })

    return redirect(url_for("inicio"))


@app.route("/salir", methods=["GET", "POST"])
def salir():
    session.clear()
    return redirect(url_for("login"))


# ==========================================================
# 5. PAGINAS WEB - RUTAS DEL LICENCIADO
# ==========================================================

@app.route("/")
def inicio():
    return render_template("index.html")

@app.route("/libros")
def pagina_libros():
    cursor = mysql.connection.cursor()
    try:
        cursor.execute(
            """
            SELECT id, titulo, autor, stock
            FROM libros
            ORDER BY id DESC
            """
        )
        libros = cursor.fetchall()
        return render_template("lista_libros.html", libros=libros)
    finally:
        cerrar_cursor(cursor)


@app.route("/registrar-libro")
def pagina_registrar_libro():
    return render_template("registrar_libro.html")


@app.route("/buscar-libro")
def pagina_buscar_libro():
    return render_template("buscar_libro.html")


@app.route("/modificar-libro/<int:id>")
def pagina_modificar_libro(id):
    cursor = mysql.connection.cursor()
    try:
        libro = obtener_libro(cursor, id)
        if libro is None:
            return "Libro no encontrado.", 404
        return render_template(
            "modificar_libro.html", id=id, libro=libro
        )
    finally:
        cerrar_cursor(cursor)


@app.route("/prestamos")
def pagina_prestamos():
    cursor = mysql.connection.cursor()
    try:
        cursor.execute(
            """
            SELECT
                p.id,
                p.libro_id,
                p.estudiante,
                p.fecha_prestamo,
                p.fecha_devolucion,
                p.estado,
                l.titulo AS libro
            FROM prestamos p
            INNER JOIN libros l ON l.id = p.libro_id
            ORDER BY p.id DESC
            """
        )
        prestamos = cursor.fetchall()
        return render_template(
            "Lista-prestamos.html", prestamos=prestamos
        )
    finally:
        cerrar_cursor(cursor)

# Ruta /biblioteca del repositorio del licenciado.
@app.route("/biblioteca")
def pagina_biblioteca():
    return render_template("prestamo.html")


# ==========================================================
# 6. ENDPOINT 1: INFORMACION DE LA API
# GET /api
# ==========================================================

@app.route("/api", methods=["GET"])
def api_inicio():
    return jsonify({
        "nombre": "Biblioteca API",
        "version": "1.0",
        "estado": "activa",
        "endpoints": [
            "GET /api/health",
            "GET /api/libros/",
            "GET /api/libros/<id>",
            "POST /api/libros",
            "PUT /api/libros/<id>",
            "PATCH /api/libros/<id>",
            "DELETE /api/libros/<id>",
            "GET /api/libros/buscar?q=python",
            "GET /api/estadisticas",
            "GET /api/libros/agotados",
            "GET /api/libros/disponibles",
            "GET /api/prestamos",
            "POST /api/prestamos",
            "PATCH /api/prestamos/<id>"
        ]
    })


# ==========================================================
# 7. ENDPOINT 2: ESTADO DE API Y MYSQL
# GET /api/health
# ==========================================================

@app.route("/api/health", methods=["GET"])
def api_health():
    cursor = None
    try:
        cursor = mysql.connection.cursor()
        cursor.execute("SELECT 1")
        resultado = cursor.fetchone()
        return jsonify({
            "estado": "ok",
            "api": "activa",
            "mysql": "conectado",
            "resultado": resultado is not None
        })
    except Exception:
        app.logger.exception("Error comprobando MySQL")
        return respuesta_error("No se pudo conectar con MySQL.", 503)
    finally:
        cerrar_cursor(cursor)

        # ==========================================================
# 8. ENDPOINT 3: LISTAR LIBROS CON PAGINACION
# GET /api/libros/  o  GET /api/libros
# ==========================================================

@app.route("/api/libros", methods=["GET"])
@app.route("/api/libros/", methods=["GET"])
def listar_libros():
    pagina = validar_entero(request.args.get("pagina", "1"), 1)
    limite = validar_entero(request.args.get("limite", "10"), 1)

    if pagina is None or limite is None:
        return respuesta_error(
            "Pagina y limite deben ser enteros positivos.", 400
        )

    if limite > 100:
        return respuesta_error("El limite maximo permitido es 100.", 400)

    desplazamiento = (pagina - 1) * limite
    cursor = mysql.connection.cursor()

    try:
        cursor.execute(
            """
            SELECT id, titulo, autor, stock
            FROM libros
            ORDER BY id DESC
            LIMIT %s OFFSET %s
            """,
            (limite, desplazamiento)
        )
        libros = cursor.fetchall()
        return jsonify({
            "exito": True,
            "pagina": pagina,
            "limite": limite,
            "cantidad": len(libros),
            "libros": libros
        })
    finally:
        cerrar_cursor(cursor)


# ==========================================================
# 9. ENDPOINT 4: OBTENER UN LIBRO
# GET /api/libros/<id>
# ==========================================================

@app.route("/api/libros/<int:id>", methods=["GET"])
def obtener_libro_api(id):
    cursor = mysql.connection.cursor()
    try:
        libro = obtener_libro(cursor, id)
        if libro is None:
            return respuesta_error("Libro no encontrado.", 404)
        return jsonify({"exito": True, "libro": libro})
    finally:
        cerrar_cursor(cursor)

        # ==========================================================
# 10. ENDPOINT 5: REGISTRAR LIBRO
# POST /api/libros
# ==========================================================

@app.route("/api/libros", methods=["POST"])
def registrar_libro():
    datos = obtener_json()
    if not isinstance(datos, dict):
        return respuesta_error("Debes enviar un objeto JSON.", 400)

    titulo = datos.get("titulo")
    autor = datos.get("autor")
    stock = validar_entero(datos.get("stock"), 0)

    if not isinstance(titulo, str) or not titulo.strip():
        return respuesta_error("El titulo es obligatorio.", 400)
    if not isinstance(autor, str) or not autor.strip():
        return respuesta_error("El autor es obligatorio.", 400)
    if stock is None:
        return respuesta_error(
            "El stock debe ser un entero mayor o igual a cero.", 400
        )

    cursor = mysql.connection.cursor()
    try:
        cursor.execute(
            """
            INSERT INTO libros (titulo, autor, stock)
            VALUES (%s, %s, %s)
            """,
            (titulo.strip(), autor.strip(), stock)
        )
        mysql.connection.commit()
        return jsonify({
            "exito": True,
            "mensaje": "Libro registrado correctamente.",
            "id": cursor.lastrowid
        }), 201
    except Exception:
        mysql.connection.rollback()
        app.logger.exception("Error registrando libro")
        return respuesta_error("No se pudo registrar el libro.", 500)
    finally:
        cerrar_cursor(cursor)

        # ==========================================================
# 11. ENDPOINT 6: ACTUALIZAR LIBRO COMPLETO
# PUT /api/libros/<id>
# ==========================================================

@app.route("/api/libros/<int:id>", methods=["PUT"])
def actualizar_libro(id):
    datos = obtener_json()
    if not isinstance(datos, dict):
        return respuesta_error("Debes enviar un objeto JSON.", 400)

    titulo = datos.get("titulo")
    autor = datos.get("autor")
    stock = validar_entero(datos.get("stock"), 0)

    if not isinstance(titulo, str) or not titulo.strip():
        return respuesta_error("Titulo invalido.", 400)
    if not isinstance(autor, str) or not autor.strip():
        return respuesta_error("Autor invalido.", 400)
    if stock is None:
        return respuesta_error("Stock invalido.", 400)

    cursor = mysql.connection.cursor()
    try:
        if obtener_libro(cursor, id) is None:
            return respuesta_error("Libro no encontrado.", 404)

        cursor.execute(
            """
            UPDATE libros
            SET titulo = %s, autor = %s, stock = %s
            WHERE id = %s
            """,
            (titulo.strip(), autor.strip(), stock, id)
        )
        mysql.connection.commit()
        return jsonify({
            "exito": True,
            "mensaje": "Libro actualizado correctamente.",
            "id": id
        })
    except Exception:
        mysql.connection.rollback()
        app.logger.exception("Error actualizando libro")
        return respuesta_error("No se pudo actualizar el libro.", 500)
    finally:
        cerrar_cursor(cursor)

        # ==========================================================
# 12. ENDPOINT 7: ACTUALIZACION PARCIAL
# PATCH /api/libros/<id>
# ==========================================================

@app.route("/api/libros/<int:id>", methods=["PATCH"])
def modificar_libro_parcial(id):
    datos = obtener_json()
    if not isinstance(datos, dict) or not datos:
        return respuesta_error(
            "Debes enviar los campos que deseas modificar.", 400
        )

    permitidos = {"titulo", "autor", "stock"}
    campos = []
    valores = []

    for campo, valor in datos.items():
        if campo not in permitidos:
            return respuesta_error("Campo no permitido: " + campo, 400)

        if campo in ("titulo", "autor"):
            if not isinstance(valor, str) or not valor.strip():
                return respuesta_error(
                    campo + " no puede estar vacio.", 400
                )
            valor = valor.strip()

        if campo == "stock":
            valor = validar_entero(valor, 0)
            if valor is None:
                return respuesta_error(
                    "El stock debe ser un entero no negativo.", 400
                )

        campos.append(campo + " = %s")
        valores.append(valor)

    valores.append(id)
    consulta = (
        "UPDATE libros SET " + ", ".join(campos) + " WHERE id = %s"
    )

    cursor = mysql.connection.cursor()
    try:
        if obtener_libro(cursor, id) is None:
            return respuesta_error("Libro no encontrado.", 404)

        cursor.execute(consulta, tuple(valores))
        mysql.connection.commit()
        return jsonify({
            "exito": True,
            "mensaje": "Libro modificado correctamente."
        })
    except Exception:
        mysql.connection.rollback()
        app.logger.exception("Error en PATCH de libro")
        return respuesta_error("No se pudo modificar el libro.", 500)
    finally:
        cerrar_cursor(cursor)
        # ==========================================================
# 13. ENDPOINT 8: ELIMINAR LIBRO
# DELETE /api/libros/<id>
# ==========================================================

@app.route("/api/libros/<int:id>", methods=["DELETE"])
def eliminar_libro(id):
    cursor = mysql.connection.cursor()
    try:
        if obtener_libro(cursor, id) is None:
            return respuesta_error("Libro no encontrado.", 404)

        cursor.execute(
            "SELECT COUNT(*) AS total FROM prestamos WHERE libro_id = %s",
            (id,)
        )
        resultado = cursor.fetchone()

        if resultado["total"] > 0:
            return respuesta_error(
                "No se puede eliminar el libro porque tiene prestamos asociados.",
                409
            )

        cursor.execute("DELETE FROM libros WHERE id = %s", (id,))
        mysql.connection.commit()
        return jsonify({
            "exito": True,
            "mensaje": "Libro eliminado correctamente.",
            "id": id
        })
    except Exception:
        mysql.connection.rollback()
        app.logger.exception("Error eliminando libro")
        return respuesta_error("No se pudo eliminar el libro.", 500)
    finally:
        cerrar_cursor(cursor)

        # ==========================================================
# 14. ENDPOINT 9: BUSCAR LIBROS
# GET /api/libros/buscar?q=python
# ==========================================================

@app.route("/api/libros/buscar", methods=["GET"])
def buscar_libros():
    termino = request.args.get("q", "").strip()
    if not termino:
        return respuesta_error(
            "Debes proporcionar un termino de busqueda.", 400
        )

    cursor = mysql.connection.cursor()
    try:
        cursor.execute(
            """
            SELECT id, titulo, autor, stock
            FROM libros
            WHERE titulo LIKE %s OR autor LIKE %s
            ORDER BY titulo
            """,
            ("%" + termino + "%", "%" + termino + "%")
        )
        libros = cursor.fetchall()
        return jsonify({
            "exito": True,
            "termino": termino,
            "cantidad": len(libros),
            "libros": libros
        })
    finally:
        cerrar_cursor(cursor)

        # ==========================================================
# 15. ENDPOINT 10: ESTADISTICAS
# GET /api/estadisticas
# ==========================================================

@app.route("/api/estadisticas", methods=["GET"])
def estadisticas():
    cursor = mysql.connection.cursor()
    try:
        cursor.execute(
            """
            SELECT
                COUNT(*) AS total_libros,
                COALESCE(SUM(stock), 0) AS total_ejemplares,
                COALESCE(SUM(CASE WHEN stock = 0 THEN 1 ELSE 0 END), 0)
                    AS libros_agotados,
                COALESCE(SUM(CASE WHEN stock > 0 THEN 1 ELSE 0 END), 0)
                    AS libros_disponibles
            FROM libros
            """
        )
        resultado = cursor.fetchone()

        cursor.execute(
            """
            SELECT COUNT(*) AS prestamos_activos
            FROM prestamos
            WHERE LOWER(estado) = 'activo'
            """
        )
        prestamos = cursor.fetchone()

        return jsonify({
            "exito": True,
            "estadisticas": resultado,
            "prestamos_activos": prestamos["prestamos_activos"]
        })
    finally:
        cerrar_cursor(cursor)


# ==========================================================
# 16. ENDPOINT 11: LIBROS AGOTADOS
# ==========================================================

@app.route("/api/libros/agotados", methods=["GET"])
def libros_agotados():
    cursor = mysql.connection.cursor()
    try:
        cursor.execute(
            """
            SELECT id, titulo, autor, stock
            FROM libros
            WHERE stock = 0
            ORDER BY titulo
            """
        )
        libros = cursor.fetchall()
        return jsonify({
            "exito": True,
            "cantidad": len(libros),
            "libros": libros
        })
    finally:
        cerrar_cursor(cursor)

        # ==========================================================
# 17. ENDPOINT 12: LIBROS DISPONIBLES
# ==========================================================

@app.route("/api/libros/disponibles", methods=["GET"])
def libros_disponibles():
    cursor = mysql.connection.cursor()
    try:
        cursor.execute(
            """
            SELECT id, titulo, autor, stock
            FROM libros
            WHERE stock > 0
            ORDER BY titulo
            """
        )
        libros = cursor.fetchall()
        return jsonify({
            "exito": True,
            "cantidad": len(libros),
            "libros": libros
        })
    finally:
        cerrar_cursor(cursor)


# ==========================================================
# 18. ENDPOINT 13: LISTAR PRESTAMOS
# Se utiliza el campo estudiante del licenciado.
# ==========================================================

@app.route("/api/prestamos", methods=["GET"])
def listar_prestamos():
    cursor = mysql.connection.cursor()
    try:
        cursor.execute(
            """
            SELECT
                p.id,
                p.libro_id,
                p.estudiante,
                p.fecha_prestamo,
                p.fecha_devolucion,
                p.estado,
                l.titulo AS libro
            FROM prestamos p
            INNER JOIN libros l ON l.id = p.libro_id
            ORDER BY p.id DESC
            """
        )
        prestamos = cursor.fetchall()
        return jsonify({
            "exito": True,
            "cantidad": len(prestamos),
            "prestamos": prestamos
        })
    finally:
        cerrar_cursor(cursor)
        # ==========================================================
# 19. ENDPOINT 14: REGISTRAR PRESTAMO
# POST /api/prestamos
# ==========================================================

@app.route("/api/prestamos", methods=["POST"])
def registrar_prestamo():
    datos = obtener_json()
    if not isinstance(datos, dict):
        return respuesta_error("Debes enviar un objeto JSON.", 400)

    libro_id = validar_entero(datos.get("libro_id"), 1)
    estudiante = datos.get("estudiante")

    if libro_id is None:
        return respuesta_error(
            "El libro_id debe ser un entero positivo.", 400
        )
    if not isinstance(estudiante, str) or not estudiante.strip():
        return respuesta_error("El estudiante es obligatorio.", 400)

    cursor = mysql.connection.cursor()
    try:
        cursor.execute(
            """
            SELECT id, titulo, stock
            FROM libros
            WHERE id = %s
            FOR UPDATE
            """,
            (libro_id,)
        )
        libro = cursor.fetchone()

        if libro is None:
            mysql.connection.rollback()
            return respuesta_error("El libro no existe.", 404)

        if libro["stock"] <= 0:
            mysql.connection.rollback()
            return respuesta_error("No hay ejemplares disponibles.", 409)

        cursor.execute(
            "UPDATE libros SET stock = stock - 1 WHERE id = %s",
            (libro_id,)
        )

        # La tabla del licenciado utiliza la columna estudiante.
        # Se asume que fecha_prestamo tiene DEFAULT CURRENT_TIMESTAMP.
        cursor.execute(
            """
            INSERT INTO prestamos (libro_id, estudiante)
            VALUES (%s, %s)
            """,
            (libro_id, estudiante.strip())
        )

        nuevo_id = cursor.lastrowid
        mysql.connection.commit()

        return jsonify({
            "exito": True,
            "mensaje": "Prestamo registrado correctamente.",
            "prestamo_id": nuevo_id,
            "libro": libro["titulo"]
        }), 201

    except Exception:
        mysql.connection.rollback()
        app.logger.exception("Error registrando prestamo")
        return respuesta_error("No se pudo registrar el prestamo.", 500)
    finally:
        cerrar_cursor(cursor)
        # ==========================================================
# 20. ENDPOINT 15: DEVOLVER PRESTAMO
# PATCH /api/prestamos/<id>
# ==========================================================

@app.route("/api/prestamos/<int:id>", methods=["PATCH"])
def devolver_prestamo(id):
    cursor = mysql.connection.cursor()
    try:
        cursor.execute(
            """
            SELECT id, libro_id, estado
            FROM prestamos
            WHERE id = %s
            FOR UPDATE
            """,
            (id,)
        )
        prestamo = cursor.fetchone()

        if prestamo is None:
            mysql.connection.rollback()
            return respuesta_error("Prestamo no encontrado.", 404)

        if str(prestamo["estado"]).lower() == "devuelto":
            mysql.connection.rollback()
            return respuesta_error(
                "Este prestamo ya fue devuelto.", 409
            )

        cursor.execute(
            """
            UPDATE prestamos
            SET fecha_devolucion = NOW(), estado = 'devuelto'
            WHERE id = %s
            """,
            (id,)
        )

        cursor.execute(
            """
            UPDATE libros
            SET stock = stock + 1
            WHERE id = %s
            """,
            (prestamo["libro_id"],)
        )

        mysql.connection.commit()
        return jsonify({
            "exito": True,
            "mensaje": "Prestamo devuelto correctamente.",
            "id": id
        })
    except Exception:
        mysql.connection.rollback()
        app.logger.exception("Error devolviendo prestamo")
        return respuesta_error(
            "No se pudo registrar la devolucion.", 500
        )
    finally:
        cerrar_cursor(cursor)
        # ==========================================================
# 21. MANEJO DE ERRORES
# ==========================================================

@app.errorhandler(404)
def error_404(error):
    if request.path.startswith("/api"):
        return respuesta_error("Recurso no encontrado.", 404)
    return "Pagina no encontrada.", 404


@app.errorhandler(405)
def error_405(error):
    if request.path.startswith("/api"):
        return respuesta_error("Metodo HTTP no permitido.", 405)
    return "Metodo no permitido.", 405


@app.errorhandler(413)
def error_413(error):
    return respuesta_error(
        "El contenido enviado supera el limite permitido.", 413
    )


@app.errorhandler(500)
def error_500(error):
    app.logger.exception("Error interno del servidor")
    if request.path.startswith("/api"):
        return respuesta_error("Error interno del servidor.", 500)
    return "Error interno del servidor.", 500


# ==========================================================
# 22. EJECUCION DEL SERVIDOR
# ==========================================================

if __name__ == "__main__":
    host = os.getenv("APP_HOST", "127.0.0.1")
    port = int(os.getenv("APP_PORT", "5000"))

    debug = os.getenv("FLASK_DEBUG", "false").lower() == "true"

    if host == "0.0.0.0":
        debug = False

    print("=" * 55)
    print("        BIBLIOTECA API - SERVIDOR FLASK")
    print("=" * 55)
    print(f"Servidor: http://{host}:{port}")
    print(f"API:      http://{host}:{port}/api")
    print(f"Health:   http://{host}:{port}/api/health")
    print("=" * 55)

    app.run(host=host, port=port, debug=debug)