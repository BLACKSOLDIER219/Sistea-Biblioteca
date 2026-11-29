async function solicitarApi(ruta, opciones = {}) {
    const metodo = (opciones.method || "GET").toUpperCase();
    const encabezados = new Headers(opciones.headers || {});
    encabezados.set("Accept", "application/json");

    const csrfToken = document.querySelector('meta[name="csrf-token"]')?.content;
    if (!["GET", "HEAD", "OPTIONS"].includes(metodo) && csrfToken) {
        encabezados.set("X-CSRF-Token", csrfToken);
    }

    const respuesta = await fetch(ruta, {
        ...opciones,
        method: metodo,
        credentials: "same-origin",
        headers: encabezados
    });
    const texto = await respuesta.text();
    let datos = null;

    if (texto) {
        try {
            datos = JSON.parse(texto);
        } catch {
            datos = { mensaje: texto };
        }
    }

    if (!respuesta.ok) {
        const detalle = datos && (datos.mensaje || datos.error);
        if (respuesta.status === 401) {
            throw new Error("Tu sesión expiró. Vuelve a iniciar sesión.");
        }
        throw new Error(detalle || "La solicitud no se pudo completar (" + respuesta.status + ").");
    }

    return datos;
}

function listaDeLibros(datos) {
    if (Array.isArray(datos)) return datos;
    return datos && Array.isArray(datos.libros) ? datos.libros : [];
}

function mostrarEstado(elemento, texto, tipo = "") {
    if (!elemento) return;
    elemento.textContent = texto;
    elemento.classList.remove("is-success", "is-error");
    if (tipo) elemento.classList.add("is-" + tipo);
}

function agregarCelda(fila, valor) {
    const celda = document.createElement("td");
    celda.textContent = valor == null ? "—" : String(valor);
    fila.appendChild(celda);
    return celda;
}

function agregarFilaVacia(tabla, columnas, texto) {
    const fila = document.createElement("tr");
    const celda = document.createElement("td");
    celda.colSpan = columnas;
    celda.className = "empty-state";
    celda.textContent = texto;
    fila.appendChild(celda);
    tabla.appendChild(fila);
}

function crearFilaLibro(libro, conAcciones = true) {
    const fila = document.createElement("tr");
    agregarCelda(fila, libro.id);
    agregarCelda(fila, libro.titulo);
    agregarCelda(fila, libro.autor);

    const celdaStock = document.createElement("td");
    const stock = document.createElement("span");
    stock.className = "stock-pill" + (Number(libro.stock) < 1 ? " is-empty" : "");
    stock.textContent = String(libro.stock);
    celdaStock.appendChild(stock);
    fila.appendChild(celdaStock);

    if (conAcciones) {
        const celdaAcciones = document.createElement("td");
        const acciones = document.createElement("div");
        acciones.className = "row-actions";

        const editar = document.createElement("a");
        editar.href = "/modificar-libro/" + encodeURIComponent(libro.id);
        editar.textContent = "Editar";
        acciones.appendChild(editar);

        const eliminar = document.createElement("button");
        eliminar.className = "text-button delete-button";
        eliminar.type = "button";
        eliminar.textContent = "Eliminar";
        eliminar.addEventListener("click", () => eliminarLibro(libro.id));
        acciones.appendChild(eliminar);

        celdaAcciones.appendChild(acciones);
        fila.appendChild(celdaAcciones);
    } else {
        fila.appendChild(document.createElement("td"));
    }

    return fila;
}

let catalogoActual = [];

async function cargarCatalogo() {
    const tabla = document.getElementById("tablaLibros");
    if (!tabla) return;

    try {
        const datos = await solicitarApi("/api/libros?pagina=1&limite=100");
        catalogoActual = listaDeLibros(datos);
        pintarCatalogo(catalogoActual);

        const total = document.getElementById("totalLibros");
        const ejemplares = document.getElementById("totalEjemplares");
        const disponibles = document.getElementById("librosDisponibles");

        if (total) total.textContent = String(datos.total ?? catalogoActual.length);
        if (ejemplares || disponibles) {
            try {
                const resumen = await solicitarApi("/api/estadisticas");
                if (ejemplares) ejemplares.textContent = String(resumen.total_ejemplares ?? 0);
                if (disponibles) disponibles.textContent = String(resumen.libros_disponibles ?? 0);
                if (total) total.textContent = String(resumen.total_libros ?? catalogoActual.length);
            } catch {
                if (ejemplares) ejemplares.textContent = String(catalogoActual.reduce((suma, libro) => suma + Number(libro.stock || 0), 0));
                if (disponibles) disponibles.textContent = String(catalogoActual.filter((libro) => Number(libro.stock) > 0).length);
            }
        }
    } catch (error) {
        tabla.replaceChildren();
        agregarFilaVacia(tabla, 5, "No se pudo cargar el catálogo.");
        mostrarEstado(document.getElementById("mensajeCatalogo"), error.message, "error");
    }
}

function pintarCatalogo(libros) {
    const tabla = document.getElementById("tablaLibros");
    if (!tabla) return;

    tabla.replaceChildren();
    if (!libros.length) {
        agregarFilaVacia(tabla, 5, "Todavía no hay libros registrados.");
        return;
    }

    libros.forEach((libro) => tabla.appendChild(crearFilaLibro(libro)));
}

async function eliminarLibro(id) {
    if (!window.confirm("¿Eliminar este libro del catálogo?")) return;

    try {
        await solicitarApi("/api/libros/" + encodeURIComponent(id), { method: "DELETE" });
        mostrarEstado(document.getElementById("mensajeCatalogo"), "Libro eliminado.", "success");
        await cargarCatalogo();
    } catch (error) {
        mostrarEstado(document.getElementById("mensajeCatalogo"), error.message, "error");
    }
}

async function registrarLibro(evento) {
    evento.preventDefault();
    const formulario = evento.currentTarget;
    const stock = Number(document.getElementById("stock").value);

    if (!Number.isInteger(stock) || stock < 0) {
        mostrarEstado(document.getElementById("mensaje"), "El stock debe ser un entero igual o mayor que cero.", "error");
        return;
    }

    const libro = {
        titulo: document.getElementById("titulo").value.trim(),
        autor: document.getElementById("autor").value.trim(),
        stock
    };

    try {
        const resultado = await solicitarApi("/api/libros", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(libro)
        });
        mostrarEstado(document.getElementById("mensaje"), resultado.mensaje || "Libro registrado correctamente.", "success");
        formulario.reset();
        document.getElementById("stock").value = "1";
    } catch (error) {
        mostrarEstado(document.getElementById("mensaje"), error.message, "error");
    }
}

async function buscarLibros(evento) {
    evento.preventDefault();
    const termino = document.getElementById("consulta").value.trim();
    const tabla = document.getElementById("resultadoBusqueda");
    const aviso = document.getElementById("mensajeBusqueda");

    try {
        let resultados;
        if (/^[1-9]\d*$/.test(termino)) {
            const libro = await solicitarApi("/api/libros/" + encodeURIComponent(termino));
            resultados = [libro];
        } else {
            const datos = await solicitarApi("/api/libros/buscar?q=" + encodeURIComponent(termino));
            resultados = Array.isArray(datos.resultados) ? datos.resultados : [];
        }

        tabla.replaceChildren();
        if (!resultados.length) {
            agregarFilaVacia(tabla, 5, "No se encontraron coincidencias.");
            mostrarEstado(aviso, "Búsqueda completada.");
            return;
        }

        resultados.forEach((libro) => tabla.appendChild(crearFilaLibro(libro, false)));
        mostrarEstado(aviso, resultados.length + (resultados.length === 1 ? " resultado." : " resultados."), "success");
    } catch (error) {
        tabla.replaceChildren();
        agregarFilaVacia(tabla, 5, error.message);
        mostrarEstado(aviso, error.message, "error");
    }
}

async function cargarLibroEditar() {
    const tarjeta = document.querySelector("[data-libro-id]");
    if (!tarjeta) return;

    try {
        const libro = await solicitarApi("/api/libros/" + encodeURIComponent(tarjeta.dataset.libroId));
        document.getElementById("editarTitulo").value = libro.titulo || "";
        document.getElementById("editarAutor").value = libro.autor || "";
        document.getElementById("editarStock").value = libro.stock ?? 0;
    } catch (error) {
        mostrarEstado(document.getElementById("mensaje"), error.message, "error");
        document.querySelectorAll("#formEditar input, #formEditar button").forEach((campo) => { campo.disabled = true; });
    }
}

async function guardarCambiosLibro(evento) {
    evento.preventDefault();
    const tarjeta = document.querySelector("[data-libro-id]");
    const stock = Number(document.getElementById("editarStock").value);

    if (!Number.isInteger(stock) || stock < 0) {
        mostrarEstado(document.getElementById("mensaje"), "El stock debe ser un entero igual o mayor que cero.", "error");
        return;
    }

    const libro = {
        titulo: document.getElementById("editarTitulo").value.trim(),
        autor: document.getElementById("editarAutor").value.trim(),
        stock
    };

    try {
        const resultado = await solicitarApi("/api/libros/" + encodeURIComponent(tarjeta.dataset.libroId), {
            method: "PUT",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(libro)
        });
        mostrarEstado(document.getElementById("mensaje"), resultado.mensaje || "Cambios guardados.", "success");
        window.setTimeout(() => { window.location.href = "/libros"; }, 650);
    } catch (error) {
        mostrarEstado(document.getElementById("mensaje"), error.message, "error");
    }
}

async function cargarLibrosDisponibles() {
    const selector = document.getElementById("libro");
    if (!selector) return;

    try {
        const datos = await solicitarApi("/api/libros?pagina=1&limite=100");
        const disponibles = listaDeLibros(datos).filter((libro) => Number(libro.stock) > 0);
        selector.replaceChildren(new Option("Selecciona un libro", ""));

        disponibles.forEach((libro) => {
            selector.add(new Option(libro.titulo + " · " + libro.autor + " · " + libro.stock + " disponibles", libro.id));
        });

        if (!disponibles.length) selector.add(new Option("No hay ejemplares disponibles", ""));
    } catch (error) {
        selector.replaceChildren(new Option("No se pudieron cargar los libros", ""));
        mostrarEstado(document.getElementById("mensaje"), error.message, "error");
    }
}

async function cargarPrestamos() {
    const tabla = document.getElementById("tablaPrestamos");
    if (!tabla) return;

    try {
        const datos = await solicitarApi("/api/prestamos");
        const pendientes = (Array.isArray(datos) ? datos : []).filter((prestamo) => String(prestamo.estado).toLowerCase() === "pendiente");
        tabla.replaceChildren();

        if (!pendientes.length) {
            agregarFilaVacia(tabla, 5, "No hay préstamos pendientes.");
            return;
        }

        pendientes.forEach((prestamo) => {
            const fila = document.createElement("tr");
            agregarCelda(fila, prestamo.id);
            agregarCelda(fila, prestamo.libro);
            agregarCelda(fila, prestamo.estudiante);
            agregarCelda(fila, prestamo.fecha_prestamo || "—");
            const celda = document.createElement("td");
            const boton = document.createElement("button");
            boton.className = "button button-secondary";
            boton.type = "button";
            boton.textContent = "Registrar devolución";
            boton.addEventListener("click", () => devolverPrestamo(prestamo.id));
            celda.appendChild(boton);
            fila.appendChild(celda);
            tabla.appendChild(fila);
        });
    } catch (error) {
        tabla.replaceChildren();
        agregarFilaVacia(tabla, 5, error.message);
    }
}

async function registrarPrestamo(evento) {
    evento.preventDefault();
    const libroId = Number(document.getElementById("libro").value);
    const estudiante = document.getElementById("estudiante").value.trim();

    try {
        const resultado = await solicitarApi("/api/prestamos", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ libro_id: libroId, estudiante })
        });
        mostrarEstado(document.getElementById("mensaje"), resultado.mensaje || "Préstamo registrado.", "success");
        document.getElementById("formPrestamo").reset();
        await Promise.all([cargarLibrosDisponibles(), cargarPrestamos()]);
    } catch (error) {
        mostrarEstado(document.getElementById("mensaje"), error.message, "error");
    }
}

async function devolverPrestamo(id) {
    try {
        const resultado = await solicitarApi("/api/prestamos/" + encodeURIComponent(id), { method: "PATCH" });
        mostrarEstado(document.getElementById("mensaje"), resultado.mensaje || "Devolución registrada.", "success");
        await Promise.all([cargarLibrosDisponibles(), cargarPrestamos()]);
    } catch (error) {
        mostrarEstado(document.getElementById("mensaje"), error.message, "error");
    }
}

document.addEventListener("DOMContentLoaded", () => {
    const tabla = document.getElementById("tablaLibros");
    if (tabla) {
        cargarCatalogo();
        const filtro = document.getElementById("filtroLibros");
        if (filtro) {
            filtro.addEventListener("input", () => {
                const termino = filtro.value.trim().toLocaleLowerCase("es");
                pintarCatalogo(catalogoActual.filter((libro) =>
                    String(libro.titulo).toLocaleLowerCase("es").includes(termino) ||
                    String(libro.autor).toLocaleLowerCase("es").includes(termino)
                ));
            });
        }
    }

    const formLibro = document.getElementById("formLibro");
    if (formLibro) formLibro.addEventListener("submit", registrarLibro);

    const formBuscar = document.getElementById("formBuscar");
    if (formBuscar) formBuscar.addEventListener("submit", buscarLibros);

    const formEditar = document.getElementById("formEditar");
    if (formEditar) {
        cargarLibroEditar();
        formEditar.addEventListener("submit", guardarCambiosLibro);
    }

    const formPrestamo = document.getElementById("formPrestamo");
    if (formPrestamo) {
        cargarLibrosDisponibles();
        cargarPrestamos();
        formPrestamo.addEventListener("submit", registrarPrestamo);
        document.getElementById("actualizarPrestamos").addEventListener("click", () => {
            Promise.all([cargarLibrosDisponibles(), cargarPrestamos()]);
        });
    }
});
