document.addEventListener("DOMContentLoaded", function () {
    console.log("VitriSena app.js script loaded (versión CON STOCK + carrito integrado).");

    // -----------------------
    // UTILIDADES
    // -----------------------
    function mostrarMensaje(mensaje, tipo = "info") {
        // Eliminar mensajes anteriores
        const mensajeAnterior = document.querySelector('.mensaje-temporal');
        if (mensajeAnterior) mensajeAnterior.remove();

        const div = document.createElement('div');
        div.className = `mensaje-temporal mensaje-${tipo}`;
        div.textContent = mensaje;

        div.style.cssText = `
            position: fixed;
            top: 100px;
            right: 20px;
            padding: 12px 20px;
            background: ${tipo === 'success' ? '#28a745' : tipo === 'error' ? '#dc3545' : '#ffc107'};
            color: white;
            border-radius: 8px;
            box-shadow: 0 6px 20px rgba(0,0,0,0.12);
            z-index: 10000;
            font-weight: 600;
            animation: slideIn 0.28s ease-out;
        `;
        document.body.appendChild(div);

        setTimeout(() => {
            div.style.animation = 'slideOut 0.28s ease-out';
            setTimeout(() => div.remove(), 280);
        }, 3000);
    }

    function formatCurrency(value) {
        try {
            // Asegurarse de que el valor sea un número antes de formatear
            const numericValue = parseFloat(value);
            if (isNaN(numericValue)) return '$' + value;
            return '$' + new Intl.NumberFormat('es-CO').format(Math.round(numericValue));
        } catch (e) {
            return '$' + value;
        }
    }

    function actualizarContadorCarrito(totalItems) {
        const cartCount = document.getElementById("cartCount");
        if (cartCount) {
            cartCount.textContent = totalItems;
            cartCount.style.transform = 'scale(1.28)';
            setTimeout(() => cartCount.style.transform = 'scale(1)', 180);
        }
    }

    // Ajustar enlaces "Seguir comprando" para que apunten a pagina_principal
    document.querySelectorAll('.btn-volver-header, .btn-volver-compras, a[href*="portada"]').forEach(a => {
        try { a.href = '/pagina_principal'; } catch (e) { /* ignore */ }
    });

    // -----------------------
    // AÑADIR PRODUCTO AL CARRITO (desde página principal / ofertas)
    // -----------------------
    document.addEventListener("click", async (e) => {
        // Añadir al carrito desde botones en product cards / offers
        if (e.target.classList.contains("add-to-cart-btn") && !e.target.disabled) {
            e.preventDefault();

            const id = e.target.dataset.id;
            const nombre = e.target.dataset.nombre;
            const precio = e.target.dataset.precio;
            const stockDisponible = parseInt(e.target.dataset.stock) || 0;
            const cantidad = 1;

            if (!id || !nombre || !precio) {
                console.error("Datos del producto incompletos");
                mostrarMensaje("Error: datos del producto incompletos.", "error");
                return;
            }

            if (stockDisponible <= 0) {
                mostrarMensaje("⚠️ Producto agotado", "warning");
                return;
            }

            try {
                const formData = new FormData();
                formData.append("id", id);
                formData.append("nombre", nombre);
                formData.append("precio", precio);
                formData.append("cantidad", cantidad);

                const response = await fetch('/agregar_al_carrito', {
                    method: 'POST',
                    body: formData,
                    headers: {
                        'X-Requested-With': 'XMLHttpRequest'
                    }
                });

                if (response.ok) {
                    const data = await response.json();
                    console.log(data.mensaje || `${nombre} añadido a la canasta 🛒`);
                    mostrarMensaje(`✅ ${nombre} añadido a la canasta`, "success");
                    actualizarContadorCarrito(data.total_items);
                } else {
                    const errorData = await response.json().catch(()=>({error: 'Error desconocido'}));
                    mostrarMensaje(errorData.error || "Error al añadir el producto", "error");
                    console.error("Error al añadir el producto al carrito:", errorData);
                }
            } catch (error) {
                console.error("Error en AJAX:", error);
                mostrarMensaje("Error de conexión. Intenta de nuevo.", "error");
            }
        }

        // (Mantengo compatibilidad con tu código antiguo: remove-item-btn)
        if (e.target.classList.contains("remove-item-btn")) {
            const id = e.target.dataset.id;
            if (id) {
                const form = document.createElement("form");
                form.method = "POST";
                form.action = `/remove_from_cart/${id}`;
                document.body.appendChild(form);
                form.submit();
            }
        }
    });

    // -----------------------
    // FILTROS DE PRODUCTOS
    // -----------------------
    const mostrarTodosBtn = document.getElementById("mostrarTodosBtn");
    const categorySelect = document.getElementById("categorySelect");
    const productCards = document.querySelectorAll(".product-card");

    function normalizeText(text) {
        if (!text) return '';
        return text.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "");
    }

    function showAllProducts() {
        productCards.forEach(p => p.style.display = "flex");
        if (categorySelect) categorySelect.value = "";
        if (mostrarTodosBtn) mostrarTodosBtn.classList.add('active-filter');
    }

    function filterProductsByCategory() {
        const selectedCategoryValue = categorySelect.value;
        const normalizedFilter = normalizeText(selectedCategoryValue);

        if (!normalizedFilter) {
            showAllProducts();
            return;
        }

        productCards.forEach(card => {
            const cardCategory = card.getAttribute('data-categoria') || '';
            const normalizedCardCategory = normalizeText(cardCategory);
            card.style.display = (normalizedCardCategory === normalizedFilter) ? 'flex' : 'none';
        });

        if (mostrarTodosBtn) mostrarTodosBtn.classList.remove('active-filter');
    }

    if (categorySelect) categorySelect.addEventListener('change', filterProductsByCategory);
    if (mostrarTodosBtn) mostrarTodosBtn.addEventListener("click", showAllProducts);
    showAllProducts();

    // -----------------------
    // OFERTAS (AJAX)
    // -----------------------
    const explorarOfertasBtn = document.getElementById("explorarOfertasBtn");
    const offersSection = document.getElementById("offersSection");
    const closeOffersBtn = document.getElementById("closeOffersBtn");
    const offersGrid = document.getElementById("offersGrid");

    if (explorarOfertasBtn && offersSection && closeOffersBtn && offersGrid) {
        explorarOfertasBtn.addEventListener("click", () => {
            offersSection.style.setProperty('display', 'flex', 'important');

            fetch("/ofertas")
                .then(res => res.json())
                .then(data => {
                    offersGrid.innerHTML = "";
                    if (!data.ofertas || data.ofertas.length === 0) {
                        offersGrid.innerHTML = "<p style='color:#333'>No hay ofertas disponibles en este momento.</p>";
                    } else {
                        data.ofertas.forEach(oferta => {
                            const card = document.createElement("div");
                            card.classList.add("offer-card");
                            const precio = oferta.precio_oferta || oferta.precio;
                            const stock = oferta.stock || 0;

                            card.innerHTML = `
                                <img src="${oferta.imagen_url ? '/static/imagen/productos/' + oferta.imagen_url : 'https://placehold.co/150x150/00A638/ffffff?text=Oferta'}" alt="${oferta.nombre}">
                                <h3>${oferta.nombre}</h3>
                                <p>${oferta.descripcion || ''}</p>
                                <p class="price">
                                    <del>${formatCurrency(oferta.precio)} / ${oferta.unidad}</del> 
                                    <strong>${formatCurrency(precio)} / ${oferta.unidad}</strong>
                                </p>
                                <div class="stock-indicator">
                                    ${stock > 0 ? 
                                        `<span class="stock-available">✅ Disponible</span>
                                        <span class="stock-quantity">Stock: ${stock} ${oferta.unidad}${stock > 1 ? 's' : ''}</span>` :
                                        `<span class="stock-unavailable">❌ Agotado</span>
                                        <span class="stock-quantity">Stock: 0 ${oferta.unidad}s</span>`
                                    }
                                </div>
                                <span class="categoria">${oferta.categoria || ''}</span>
                                <button 
                                    class="add-to-cart-btn ${stock <= 0 ? 'disabled' : ''}" 
                                    data-id="${oferta.id}" 
                                    data-nombre="${oferta.nombre}" 
                                    data-precio="${precio}"
                                    data-stock="${stock}"
                                    ${stock <= 0 ? 'disabled' : ''}>
                                    ${stock > 0 ? 'Añadir a Canasta' : 'No Disponible'}
                                </button>
                            `;
                            offersGrid.appendChild(card);
                        });
                    }
                })
                .catch(err => {
                    console.error("Error cargando ofertas:", err);
                    offersGrid.innerHTML = "<p style='color:red'>Error cargando las ofertas.</p>";
                });
        });

        closeOffersBtn.addEventListener("click", () => offersSection.style.display = "none");
        window.addEventListener("click", (e) => {
            if (e.target === offersSection) offersSection.style.display = "none";
        });
    }

    // -----------------------
    // PQRS
    // -----------------------
    const pqrsForm = document.getElementById("pqrsForm");
    const pqrsMessageContainer = document.getElementById("pqrsMessageContainer");

    if (pqrsForm) {
        pqrsForm.addEventListener("submit", async (e) => {
            e.preventDefault();
            if (pqrsMessageContainer) {
                pqrsMessageContainer.innerHTML = "";
                pqrsMessageContainer.style.display = "none";
            }
            const formData = new FormData(pqrsForm);

            try {
                const response = await fetch('/pqrs', {
                    method: 'POST',
                    body: formData,
                    headers: { 'X-Requested-With': 'XMLHttpRequest' }
                });

                if (response.ok) {
                    const data = await response.json();
                    displayPqrsMessage(data.mensaje, data.categoria);
                    if (data.categoria === 'success') pqrsForm.reset();
                } else {
                    displayPqrsMessage("Error interno del servidor. Inténtalo de nuevo más tarde.", "danger");
                    console.error("Error del servidor al enviar PQRS:", response.status, response.statusText);
                }
            } catch (error) {
                console.error("Error de red al enviar PQRS:", error);
                displayPqrsMessage("Error de conexión. Verifica tu internet e inténtalo de nuevo.", "danger");
            }
        });
    }

    function displayPqrsMessage(message, category) {
        if (!pqrsMessageContainer) {
            console.log(`PQRS ${category.toUpperCase()}: ${message}`);
            return;
        }
        const bgColor = category === 'success' ? '#d4edda' : '#f8d7da';
        const textColor = category === 'success' ? '#155724' : '#721c24';
        const borderColor = category === 'success' ? '#c3e6cb' : '#f5c6cb';

        pqrsMessageContainer.innerHTML = `
            <div style="padding: 15px; margin-bottom: 20px; border: 1px solid ${borderColor}; border-radius: 4px; background-color: ${bgColor}; color: ${textColor}; font-weight: bold;">
                ${message}
            </div>
        `;
        pqrsMessageContainer.style.display = "block";
    }

    // -----------------------
    // === CARRITO: manejar + / - / eliminar / vaciar / proceder al pago ===
    // -----------------------
    
    // impuesto incluido siempre (19%) y
    // Helper para encontrar fila y actualizar elementos
    const getRowById = (id) => document.querySelector(`tr.carrito-item[data-id="${id}"]`);
    // Actualiza subtotal, impuesto y total
    const updateTotalsOnPage = (nuevoSubtotal) => {
    const subtotalEl = document.getElementById('subtotal');
    const impuestoEl = document.getElementById('impuesto');
    const totalEl = document.getElementById('total');

    const iva = Math.round(nuevoSubtotal * 0.19);
    const total = nuevoSubtotal + iva;

    if (subtotalEl) subtotalEl.textContent = formatCurrency(nuevoSubtotal);
    if (impuestoEl) impuestoEl.textContent = formatCurrency(iva);
    if (totalEl) totalEl.textContent = formatCurrency(total);
};

    // Delegación de eventos para botones del carrito
    document.addEventListener('click', async (e) => {
        // + aumentar cantidad
        if (e.target.classList.contains('btn-mas')) {
            const productoId = e.target.dataset.id;
            if (!productoId) return;
            try {
                const res = await fetch('/actualizar_cantidad', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                        'X-Requested-With': 'XMLHttpRequest'
                    },
                    body: JSON.stringify({ producto_id: productoId, action: 'increase' })
                });
                const data = await res.json();
                if (!res.ok || !data.success) {
                    mostrarMensaje(data.error || 'No se pudo aumentar la cantidad', 'error');
                    return;
                }
                const row = getRowById(productoId);
                if (row) {
                    const cantidadDisplay = row.querySelector('.cantidad-display');
                    const subtotalEl = row.querySelector('.subtotal strong');
                    const btnMas = row.querySelector('.btn-mas');
                    const btnMenos = row.querySelector('.btn-menos');
                    const stockInfo = row.querySelector('.stock-info');

                    cantidadDisplay.textContent = data.nueva_cantidad;
                    if (subtotalEl) subtotalEl.textContent = formatCurrency(data.nuevo_subtotal);
                    if (stockInfo) stockInfo.textContent = `Stock: ${data.stock}`;
                    if (btnMas) btnMas.disabled = data.nueva_cantidad >= data.stock;
                    if (btnMenos) btnMenos.disabled = data.nueva_cantidad <= 1;
                }
                updateTotalsOnPage(data.total_venta);
                actualizarContadorCarrito(data.total_items);
            } catch (err) {
                console.error('Error al aumentar cantidad:', err);
                mostrarMensaje('Error de conexión al aumentar la cantidad.', 'error');
            }
        }

        // - disminuir cantidad
        if (e.target.classList.contains('btn-menos')) {
            const productoId = e.target.dataset.id;
            if (!productoId) return;
            try {
                const res = await fetch('/actualizar_cantidad', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                        'X-Requested-With': 'XMLHttpRequest'
                    },
                    body: JSON.stringify({ producto_id: productoId, action: 'decrease' })
                });
                const data = await res.json();
                if (!res.ok || !data.success) {
                    mostrarMensaje(data.error || 'No se pudo disminuir la cantidad', 'error');
                    return;
                }
                const row = getRowById(productoId);
                if (row) {
                    const cantidadDisplay = row.querySelector('.cantidad-display');
                    const subtotalEl = row.querySelector('.subtotal strong');
                    const btnMas = row.querySelector('.btn-mas');
                    const btnMenos = row.querySelector('.btn-menos');
                    const stockInfo = row.querySelector('.stock-info');

                    cantidadDisplay.textContent = data.nueva_cantidad;
                    if (subtotalEl) subtotalEl.textContent = formatCurrency(data.nuevo_subtotal);
                    if (stockInfo) stockInfo.textContent = `Stock: ${data.stock}`;
                    if (btnMas) btnMas.disabled = data.nueva_cantidad >= data.stock;
                    if (btnMenos) btnMenos.disabled = data.nueva_cantidad <= 1;
                }
                updateTotalsOnPage(data.total_venta);
                actualizarContadorCarrito(data.total_items);
            } catch (err) {
                console.error('Error al disminuir cantidad:', err);
                mostrarMensaje('Error de conexión al disminuir la cantidad.', 'error');
            }
        }

        // eliminar producto
        if (e.target.classList.contains('btn-eliminar')) {
            const productoId = e.target.dataset.id;
            const nombre = e.target.dataset.nombre || '';
            if (!productoId) return;
            if (!confirm(`¿Eliminar "${nombre}" del carrito?`)) return;
            try {
                const res = await fetch('/eliminar_del_carrito', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                        'X-Requested-With': 'XMLHttpRequest'
                    },
                    body: JSON.stringify({ producto_id: productoId })
                });
                const data = await res.json();
                if (!res.ok || !data.success) {
                    mostrarMensaje(data.error || 'No se pudo eliminar el producto', 'error');
                    return;
                }
                const row = getRowById(productoId);
                if (row) row.remove();
                updateTotalsOnPage(data.total_venta);
                actualizarContadorCarrito(data.total_items);
                if (data.total_items === 0) window.location.reload();
                mostrarMensaje('Producto eliminado', 'success');
            } catch (err) {
                console.error('Error al eliminar producto:', err);
                mostrarMensaje('Error de conexión al eliminar producto.', 'error');
            }
        }
    }); // fin delegación click carrito

    // Botón vaciar carrito
    const btnVaciar = document.getElementById('btnVaciarCarrito');
    if (btnVaciar) {
        btnVaciar.addEventListener('click', async () => {
            if (!confirm('¿Estás seguro(a) de vaciar todo el carrito?')) return;
            try {
                const res = await fetch('/vaciar_carrito', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                        'X-Requested-With': 'XMLHttpRequest'
                    },
                    body: JSON.stringify({})
                });
                const data = await res.json();
                if (!res.ok || !data.success) {
                    mostrarMensaje(data.error || 'No se pudo vaciar el carrito', 'error');
                    return;
                }
                window.location.reload();
            } catch (err) {
                console.error('Error al vaciar carrito:', err);
                mostrarMensaje('Error de conexión al vaciar carrito.', 'error');
            }
        });
    }


// Proceder al pago (mostrar y ocultar solo el resumen del pedido)
const btnFacturar = document.getElementById('btnFacturar');
const formFacturar = document.getElementById('formFacturar');
const btnCancelarForm = document.getElementById('btnCancelarForm');
const resumenCard = document.querySelector('.carrito-resumen'); // solo el cuadro blanco

if (btnFacturar && formFacturar && resumenCard) {
    btnFacturar.addEventListener('click', () => {
        resumenCard.style.display = 'none'; // Oculta solo el cuadro blanco
        formFacturar.style.display = 'flex'; // Muestra el formulario
        formFacturar.scrollIntoView({ behavior: 'smooth' });
    });
}

if (btnCancelarForm && formFacturar && resumenCard) {
    btnCancelarForm.addEventListener('click', () => {
        formFacturar.style.display = 'none'; // Oculta el formulario
        resumenCard.style.display = 'flex';  // Vuelve a mostrar el cuadro blanco
        resumenCard.scrollIntoView({ behavior: 'smooth' });
    });
}


    // Prevenir envío de factura si no hay total
    const facturaForm = document.querySelector('.factura-form');
    function parseCurrencyToNumber(text) {
        if (!text) return 0;
        // Remueve todo excepto números, el signo negativo, y el punto decimal si usas notación decimal
        const num = text.replace(/[$,.]/g, ''); 
        return num ? parseInt(num, 10) : 0;
    }
    if (facturaForm) {
        facturaForm.addEventListener('submit', (e) => {
            const totalEl = document.getElementById('total');
            // Se asume que formatCurrency('#,###') deja solo el número si se quitan '$' y ','
            const totalVal = totalEl ? parseCurrencyToNumber(totalEl.textContent) : 0;
            if (!totalVal || totalVal <= 0) {
                e.preventDefault();
                mostrarMensaje('No hay productos en el carrito para facturar.', 'warning');
            }
        });
    }

    // Inicial: deshabilitar botones según stock actual (por si la plantilla no lo dejó perfecto)
    document.querySelectorAll('tr.carrito-item').forEach(row => {
        const stockInfo = row.querySelector('.stock-info');
        // Extrae solo los dígitos del texto de stock (ej: "Stock: 5 unidades" -> 5)
        const stock = stockInfo ? parseInt(stockInfo.textContent.replace(/[^\d]+/g, '')) || 0 : 0; 
        const cantidadDisplay = row.querySelector('.cantidad-display');
        const qty = cantidadDisplay ? parseInt(cantidadDisplay.textContent) : 0;
        const btnMas = row.querySelector('.btn-mas');
        const btnMenos = row.querySelector('.btn-menos');

        if (btnMas) btnMas.disabled = qty >= stock;
        if (btnMenos) btnMenos.disabled = qty <= 1;
    });

    // -----------------------
    // MOSTRAR / OCULTAR CONTRASEÑA 👁️
    // -----------------------
    const togglePassword = document.getElementById("togglePassword");
    const passwordInput = document.getElementById("password");

    if (togglePassword && passwordInput) {
        togglePassword.addEventListener("click", () => {
            const isPassword = passwordInput.type === "password";
            passwordInput.type = isPassword ? "text" : "password";

            // Cambiar el ícono (requiere que las clases 'fa-eye' y 'fa-eye-slash' existan en tu librería)
            togglePassword.classList.toggle("fa-eye");
            togglePassword.classList.toggle("fa-eye-slash");
        });
    }

    // Agregar animaciones CSS dinámicamente (mantener al final del archivo)
    const style = document.createElement('style');
    style.textContent = `
        @keyframes slideIn {
            from { transform: translateX(100%); opacity: 0; }
            to { transform: translateX(0); opacity: 1; }
        }
        @keyframes slideOut {
            from { transform: translateX(0); opacity: 1; }
            to { transform: translateX(100%); opacity: 0; }
        }
        #cartCount { transition: transform 0.2s ease; }
    `;
    document.head.appendChild(style);
});