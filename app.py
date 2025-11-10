"""
Sistema de Gestión de Granja CBC
================================
Aplicación Flask para gestión de productos, usuarios, ventas y administración.

Autor: Hilda Anaya ,Yuliana Peña ; Camila Oviedo ; Jordan Mendoza , Erick Contreras
Fecha: agosto - noviembre 2025

Características principales:
- Autenticación de usuarios con bcrypt
- Panel de administración para gestión de inventario
- Sistema de carrito de compras
- Generación de facturas en PDF
- Envío de correos con SendGrid
- Alertas de vencimiento de productos
- Sistema PQRS (Peticiones, Quejas, Reclamos y Sugerencias)
"""

from flask import Flask, request, render_template, redirect, url_for, session, flash, jsonify
from flask_bcrypt import Bcrypt
from flask_mysqldb import MySQL
import MySQLdb.cursors
from sendgrid import SendGridAPIClient
from sendgrid.helpers.mail import Mail, Attachment, FileContent, FileName, FileType, Disposition
from itsdangerous import URLSafeTimedSerializer as Serializer
from itsdangerous import SignatureExpired, BadSignature
import os
from dotenv import load_dotenv
from datetime import datetime
from MySQLdb import Error as MySQLdbError 
from functools import wraps
from io import BytesIO
import base64
import qrcode
from flask import make_response
from weasyprint import HTML, CSS
from datetime import datetime, timedelta
from decimal import Decimal


# ============================================================================
# CONFIGURACIÓN INICIAL
# ============================================================================

# Cargar variables de entorno desde archivo .env
load_dotenv()

# Inicialización de la aplicación Flask
app = Flask(__name__)
bcrypt = Bcrypt(app)

# Clave secreta para sesiones (esencial para seguridad)
app.secret_key = os.getenv("FLASK_SECRET_KEY", "clave_por_defecto_insegura")

# Configuración de conexión a MySQL
app.config['MYSQL_HOST'] = os.getenv("MYSQL_HOST", "localhost")
app.config['MYSQL_USER'] = os.getenv("MYSQL_USER", "root")
app.config['MYSQL_PASSWORD'] = os.getenv("MYSQL_PASSWORD", "")
app.config['MYSQL_DB'] = os.getenv("MYSQL_DB", "bd_granjacbc")

# Inicializar extensión MySQL
mysql = MySQL(app)

# Configuración de SendGrid para envío de correos
SENDGRID_API_KEY = os.getenv('SENDGRID_API_KEY')

# Serializador para tokens de restablecimiento de contraseña
serializer = Serializer(app.secret_key, salt='password-reset-salt')


# ============================================================================
# FUNCIONES DE UTILIDAD
# ============================================================================

def enviar_email(destinatario, asunto, cuerpo, adjuntos=None):
    """
    Envía un correo electrónico usando la API de SendGrid.
    
    Args:
        destinatario (str): Email del destinatario
        asunto (str): Asunto del correo
        cuerpo (str): Contenido HTML del correo
        adjuntos (list, optional): Lista de tuplas (nombre_archivo, tipo_mime, contenido_bytes)
    
    Returns:
        bool: True si se envió correctamente, False en caso contrario
    """
    mensaje = Mail(
        from_email='yuli2002003@gmail.com',
        to_emails=destinatario,
        subject=asunto,
        html_content=cuerpo
    )
    
    # Agregar adjuntos si existen
    if adjuntos:
        for nombre_archivo, tipo_mime, contenido in adjuntos:
            encoded = base64.b64encode(contenido).decode()
            attachment = Attachment(
                FileContent(encoded),
                FileName(nombre_archivo),
                FileType(tipo_mime),
                Disposition('attachment')
            )
            mensaje.attachment = attachment

    try:
        sg = SendGridAPIClient(SENDGRID_API_KEY)
        response = sg.send(mensaje)
        print(f"Correo enviado con éxito. Código de estado: {response.status_code}")
    except Exception as e:
        # Imprime el error si falla el envío
        print(f"Error al enviar el correo: {e}")


# Decorador para requerir sesión de administrador
def admin_login_required(f):
    """
    Decorador que verifica si el usuario tiene permisos de administrador.
    
    Si el usuario no está logueado o no es administrador, redirige al login.
    """
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not session.get('loggedin') or not session.get('is_admin'):
            flash('Acceso denegado. Solo administradores pueden acceder a este panel.', 'danger')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function



# ============================================================================
# RUTAS PÚBLICAS
# ============================================================================

@app.before_request
def verificar_suspension_usuario():
    """Evita que un usuario suspendido navegue por el sitio."""
    # --- 1️⃣ ENDPOINTS que deben poder verse sin estar logueado ---
    rutas_publicas = {
        'home',
        'login',
        'quienes_somos',
        'terminos_privacidad',
        'static'
    }

    # --- 2️⃣ Si Flask aún no ha determinado el endpoint ---
    if not request.endpoint:
        return

    # --- 3️⃣ Mostrar qué endpoint está intentando cargar ---
    print(f"🔍 Endpoint actual: {request.endpoint}")

    # --- 4️⃣ Si la ruta actual es pública, no hacer nada ---
    if request.endpoint in rutas_publicas:
        print("✅ Ruta pública, no se bloquea el acceso.")
        return

    # --- 5️⃣ Si el usuario está logueado y NO es admin ---
    if 'loggedin' in session and not session.get('is_admin', False):
        cursor = mysql.connection.cursor(MySQLdb.cursors.DictCursor)
        cursor.execute("""
            SELECT estado, observacion, fecha_reactivacion
            FROM clientes
            WHERE id_usuario = %s
        """, (session['id'],))
        cliente = cursor.fetchone()
        cursor.close()
        
        print(f"🧠 Cliente obtenido: {cliente}")  # <-- AGREGA ESTA LÍNEA

        # --- 6️⃣ Si el usuario está suspendido ---
        if cliente and cliente['estado'] == 'suspendido':
            fecha_reac = cliente['fecha_reactivacion'].strftime('%Y-%m-%d %H:%M:%S')
            flash(f"⚠️ Tu cuenta está suspendida hasta {fecha_reac}. Motivo: {cliente['observacion']}", "danger")
            session.clear()
            print("🚫 Usuario suspendido. Se redirige al home.")
            return redirect(url_for('home'))

    print("➡️ Acceso permitido.")


@app.route('/')
def home():
    """Página de portada/inicio del sitio."""
    return render_template('portada.html')


@app.route('/quienes_somos')
def quienes_somos():
    return render_template('quienes_somos.html')


@app.route('/terminos_privacidad')
def terminos_privacidad():
    origen = request.args.get('origen', 'portada')
    return render_template('terminos_privacidad.html', origen=origen)




@app.route('/login', methods=['GET', 'POST'])
def login():
    """
    Maneja el inicio de sesión de usuarios.
    Verifica credenciales y establece sesión.
    Redirige a panel de admin si el rol es 'administrador',
    de lo contrario a la página principal.
    """
    # 🔹 Limpia sesiones previas
    session.clear()

    if request.method == 'POST':
        nombre_usuario = request.form.get('nombre_usuario')
        clave = request.form.get('clave')

        cursor = mysql.connection.cursor(MySQLdb.cursors.DictCursor)
        cursor.execute('SELECT * FROM usuarios WHERE nombre_usuario = %s', (nombre_usuario,))
        usuario = cursor.fetchone()
        cursor.close()

        # --- Verificar si existe el usuario y la contraseña coincide ---
        if usuario and bcrypt.check_password_hash(usuario['clave'], clave):

            # 🔍 Si es un cliente, verificar si está suspendido
            if usuario['usuario_rol'] != 'administrador':
                cursor2 = mysql.connection.cursor(MySQLdb.cursors.DictCursor)
                cursor2.execute("""
                    SELECT estado, observacion, fecha_reactivacion 
                    FROM clientes 
                    WHERE id_usuario = %s
                """, (usuario['id_usuario'],))
                cliente = cursor2.fetchone()
                cursor2.close()

                # 🚫 Si el cliente está suspendido
                if cliente and cliente['estado'] == 'suspendido':
                    fecha_reac = cliente['fecha_reactivacion'].strftime('%Y-%m-%d %H:%M:%S')
                    flash(f"⚠️ Tu cuenta está suspendida hasta {fecha_reac}. Motivo: {cliente['observacion']}", "danger")
                    return redirect(url_for('home'))

            # ✅ Si todo bien, establecer sesión
            session['loggedin'] = True
            session['id'] = usuario['id_usuario']
            session['nombre_usuario'] = usuario['nombre_usuario']
            session['correo'] = usuario['correo']
            session['usuario_rol'] = usuario.get('usuario_rol', '')
            session['is_admin'] = (usuario.get('usuario_rol') == 'administrador')

            # 🔀 Redirigir según el rol
            if session['is_admin']:
                flash('Has iniciado sesión como administrador.', 'info')
                return redirect(url_for('administrador'))
            else:
                flash('Has iniciado sesión correctamente.', 'success')
                return redirect(url_for('pagina_principal'))

        else:
            flash('Usuario o contraseña incorrectos.', 'danger')

    return render_template('login.html')



@app.route('/register', methods=['GET', 'POST'])
def register():
    """
    Maneja el registro de nuevos usuarios.
    
    Verifica que el usuario/correo no existan y crea un nuevo registro
    con contraseña hasheada.
    """
    if request.method == 'POST':
        nombre_usuario = request.form.get('nombre_usuario')
        correo = request.form.get('correo')
        clave = request.form.get('clave')

        cursor = mysql.connection.cursor(MySQLdb.cursors.DictCursor)
        cursor.execute(
            'SELECT * FROM usuarios WHERE nombre_usuario = %s OR correo = %s',
            (nombre_usuario, correo)
        )
        usuario_existente = cursor.fetchone()

        if usuario_existente:
            flash('Ese usuario o correo ya está registrado.', 'danger')
            cursor.close()
            return redirect(url_for('register'))

        # Hashear contraseña
        clave_hash = bcrypt.generate_password_hash(clave).decode('utf-8')

        # Insertar nuevo usuario
        cursor.execute(
            '''INSERT INTO usuarios (nombre_usuario, correo, clave, estado, fecha_creacion)
               VALUES (%s, %s, %s, %s, NOW())''',
            (nombre_usuario, correo, clave_hash, "activo")
        )
        mysql.connection.commit()
        cursor.close()

        flash('Usuario registrado exitosamente. Ya puedes iniciar sesión.', 'success')
        return redirect(url_for('login'))

    return render_template('register.html')


@app.route('/recuperar_contraseña', methods=['GET', 'POST'])
def recuperar_contraseña():
    """
    Inicia el proceso de recuperación de contraseña.
    
    Genera un token temporal y envía un correo con el enlace de recuperación.
    """
    if request.method == 'POST':
        correo = request.form.get('correo')
        
        cursor = mysql.connection.cursor(MySQLdb.cursors.DictCursor)
        cursor.execute('SELECT * FROM usuarios WHERE correo = %s', (correo,))
        usuario = cursor.fetchone()
        cursor.close()

        if usuario:
            # Generar token con validez de 1 hora
            token = serializer.dumps(correo)
            link = url_for('restablecer_contrasena', token=token, _external=True)
            cuerpo = '''
                <h2>Recuperación de Contraseña</h2>
                <p>Hola,</p>
                <p>Has solicitado restablecer tu contraseña.</p>
                <p>Haz clic en el siguiente enlace para continuar:</p>
                <p><a href="{0}">Restablecer Contraseña</a></p>
                <p>Este enlace expira en 1 hora.</p>
                <p>Si no solicitaste esto, ignora este mensaje.</p>
            '''.format(link)
            enviar_email(correo, "Recuperación de contraseña", cuerpo)
            flash("Correo de recuperación enviado. Revisa tu bandeja de entrada.", "success")
        else:
            flash("No existe un usuario con ese correo.", "danger")

    return render_template('recuperar_contraseña.html')


@app.route('/restablecer_contrasena/<token>', methods=['GET', 'POST'])
def restablecer_contrasena(token):
    """
    Permite al usuario restablecer su contraseña usando un token válido.
    
    Args:
        token (str): Token generado en recuperar_contraseña
    """
    try:
        # Verificar token (válido por 1 hora)
        correo = serializer.loads(token, max_age=3600)
    except SignatureExpired:
        flash('El enlace ha expirado. Solicita uno nuevo.', 'danger')
        return redirect(url_for('recuperar_contraseña'))
    except BadSignature:
        flash('El enlace no es válido.', 'danger')
        return redirect(url_for('recuperar_contraseña'))

    if request.method == 'POST':
        nueva_clave = request.form.get('nueva_contrasena')
        clave_hash = bcrypt.generate_password_hash(nueva_clave).decode('utf-8')
        cursor = mysql.connection.cursor()
        cursor.execute('UPDATE usuarios SET clave = %s WHERE correo = %s', (clave_hash, correo))
        mysql.connection.commit()
        cursor.close()
        
        flash('Contraseña restablecida con éxito. Ya puedes iniciar sesión.', 'success')
        return redirect(url_for('login'))

    return render_template('restablecer_contraseña.html')

# --- RUTAS DEl USUARIO ---
@app.route('/perfil')
def mi_perfil():
    """Muestra el perfil del usuario logueado."""
    if not session.get('loggedin'):
        flash('Debes iniciar sesión para ver tu perfil.', 'warning')
        return redirect(url_for('login'))
    
    usuario = session.get("nombre_usuario", "Invitado")
    email = session.get("correo", "correo@ejemplo.com")
    return render_template("mi_perfil.html", usuario=usuario, email=email)

@app.route('/logout')
def logout():
    """Cierra la sesión del usuario y limpia todos los datos de sesión."""
    session.clear()
    flash('Has cerrado sesión correctamente.', 'info')
    return redirect(url_for('home'))


@app.route("/pagina_principal")
def pagina_principal():
    """ Página principal de la tienda. Muestra todos los productos disponibles con sus categorías y stock. """
    cursor = mysql.connection.cursor(MySQLdb.cursors.DictCursor)
    # Obtener productos con información de categoría Y STOCK
    cursor.execute("""
        SELECT p.id_producto AS id, p.nombre AS nombre, p.descripcion AS descripcion,
               p.unidad AS unidad, p.precio_unidad AS precio, p.precio_oferta AS precio_oferta,
               p.en_oferta AS en_oferta, p.estado AS estado, p.stock AS stock,
               p.fecha_vencimiento AS vencimiento, p.imagen_url AS imagen_url,
               c.nombre_cat AS categoria
        FROM producto p
        INNER JOIN categoria c ON p.id_categoria = c.id_categoria
        WHERE p.estado = 'disponible'
        ORDER BY p.id_producto DESC
    """)
    productos = cursor.fetchall()
    # Obtener todas las categorías para filtros
    cursor.execute("SELECT * FROM categoria")
    categorias = cursor.fetchall()
    cursor.close()
    return render_template('pagina_principal.html', producto=productos, categoria=categorias)

@app.route('/ofertas')
def ofertas():
    """ Retorna productos en oferta en formato JSON con stock. Útil para actualización dinámica de contenido. """
    cursor = mysql.connection.cursor(MySQLdb.cursors.DictCursor)
    cursor.execute("""
        SELECT p.id_producto AS id, p.nombre AS nombre, p.descripcion AS descripcion,
               p.unidad AS unidad, p.precio_unidad AS precio, p.precio_oferta AS precio_oferta,
               p.en_oferta AS en_oferta, p.stock AS stock,
               c.nombre_cat AS categoria, p.imagen_url AS imagen_url
        FROM producto p
        INNER JOIN categoria c ON p.id_categoria = c.id_categoria
        WHERE p.en_oferta = 1 AND p.estado = 'disponible'
    """)
    ofertas_list = cursor.fetchall()
    cursor.close()
    return jsonify({"ofertas": ofertas_list})

# ============================================================================
# CARRITO DE COMPRAS - VERSIÓN MEJORADA CON STOCK
# ============================================================================

@app.route('/carrito')
def carrito():
    """Muestra el carrito de compras con stock actualizado en tiempo real"""
    carrito = session.get('carrito', [])
    
    # 🔹 Actualizar stock en tiempo real desde la BD
    cursor = mysql.connection.cursor(MySQLdb.cursors.DictCursor)
    for item in carrito:
        # Convertir items antiguos que tengan 'precio' a 'precio_unidad'
        if 'precio' in item and 'precio_unidad' not in item:
            item['precio_unidad'] = item.pop('precio')

        # Obtener stock actual del producto
        cursor.execute("SELECT stock FROM producto WHERE id_producto = %s", (item['id'],))
        producto = cursor.fetchone()
        item['stock'] = producto['stock'] if producto else 0

    cursor.close()

    # 🔹 Calcular subtotal, impuesto y total
    subtotal = sum(item['precio_unidad'] * item['cantidad'] for item in carrito)
    impuesto = round(subtotal * 0.19, 2)
    total_venta = subtotal + impuesto

    # 🔹 Actualizar la sesión
    session['carrito'] = carrito
    session.modified = True

    return render_template(
        'carrito.html',
        carrito=carrito,
        subtotal=subtotal,
        impuesto=impuesto,
        total_venta=total_venta
    )


@app.route('/agregar_al_carrito', methods=['POST'])
def agregar_al_carrito():
    """Agrega un producto al carrito con validación de stock"""
    try:
        id_producto = request.form.get('id')
        nombre = request.form.get('nombre')
        precio = request.form.get('precio')
        cantidad = int(request.form.get('cantidad', 1))
        if not id_producto or not nombre or not precio:
            return jsonify({'error': 'Faltan datos necesarios'}), 400
        precio = float(precio)
        # Verificar stock disponible en BD
        cursor = mysql.connection.cursor(MySQLdb.cursors.DictCursor)
        cursor.execute("SELECT stock FROM producto WHERE id_producto = %s", (id_producto,))
        producto = cursor.fetchone()
        cursor.close()
        if not producto:
            return jsonify({'error': 'Producto no encontrado'}), 404
        stock_disponible = producto['stock']
        if stock_disponible <= 0:
            return jsonify({'error': 'Producto agotado'}), 400
        # Verificar carrito actual
        carrito = session.get('carrito', [])
        producto_en_carrito = None
        for item in carrito:
            if str(item['id']) == str(id_producto):
                producto_en_carrito = item
                break
        if producto_en_carrito:
            nueva_cantidad = producto_en_carrito['cantidad'] + cantidad
            if nueva_cantidad > stock_disponible:
                return jsonify({
                    'error': f'Stock insuficiente. Disponible: {stock_disponible}'
                }), 400
            producto_en_carrito['cantidad'] = nueva_cantidad
            producto_en_carrito['stock'] = stock_disponible
        else:
            if cantidad > stock_disponible:
                return jsonify({
                    'error': f'Stock insuficiente. Disponible: {stock_disponible}'
                }), 400
            carrito.append({
                'id': str(id_producto),
                'nombre': nombre,
                'precio_unidad': precio,
                'cantidad': cantidad,
                'stock': stock_disponible
            })
        session['carrito'] = carrito
        session.modified = True
        total_items = sum(item['cantidad'] for item in carrito)
        return jsonify({
            'success': True,
            'mensaje': f'{nombre} añadido al carrito',
            'total_items': total_items
        })
    except ValueError:
        return jsonify({'error': 'Precio o cantidad inválidos'}), 400
    except Exception as e:
        print(f"Error en agregar_al_carrito: {e}")
        return jsonify({'error': 'Error al agregar producto'}), 500


@app.route('/actualizar_cantidad', methods=['POST'])
def actualizar_cantidad():
    """Actualiza la cantidad de un producto en el carrito (aumentar o disminuir)"""
    try:
        data = request.get_json()
        producto_id = str(data.get('producto_id'))
        action = data.get('action')  # 'increase' o 'decrease'
        carrito = session.get('carrito', [])
        # Buscar producto en BD para verificar stock
        cursor = mysql.connection.cursor(MySQLdb.cursors.DictCursor)
        cursor.execute("SELECT stock FROM producto WHERE id_producto = %s", (producto_id,))
        producto = cursor.fetchone()
        cursor.close()
        if not producto:
            return jsonify({'error': 'Producto no encontrado', 'success': False}), 404
        stock_disponible = producto['stock']
        # Buscar item en el carrito
        item = None
        for cart_item in carrito:
            if str(cart_item['id']) == producto_id:
                item = cart_item
                break
        if not item:
            return jsonify({'error': 'Producto no está en el carrito', 'success': False}), 404
        # Actualizar cantidad según acción
        if action == 'increase':
            if item['cantidad'] >= stock_disponible:
                return jsonify({
                    'error': f'Stock máximo alcanzado ({stock_disponible} unidades)',
                    'success': False
                }), 400
            item['cantidad'] += 1
            mensaje = 'Cantidad aumentada'
        elif action == 'decrease':
            if item['cantidad'] <= 1:
                return jsonify({
                    'error': 'Cantidad mínima es 1',
                    'success': False
                }), 400
            item['cantidad'] -= 1
            mensaje = 'Cantidad disminuida'
        else:
            return jsonify({'error': 'Acción no válida', 'success': False}), 400
        # Actualizar stock en el item
        item['stock'] = stock_disponible
        session['carrito'] = carrito
        session.modified = True
        # Calcular nuevo total
        total = sum(i['precio_unidad'] * i['cantidad'] for i in carrito)
        return jsonify({
            'success': True,
            'mensaje': mensaje,
            'producto_id': producto_id,
            'nueva_cantidad': item['cantidad'],
            'nuevo_subtotal': item['precio_unidad'] * item['cantidad'],
            'total_venta': total,
            'total_items': len(carrito),
            'stock': stock_disponible
        })
    except Exception as e:
        print(f"Error en actualizar_cantidad: {e}")
        return jsonify({'error': 'Error al actualizar cantidad', 'success': False}), 500

@app.route('/eliminar_del_carrito', methods=['POST'])
def eliminar_del_carrito():
    """Elimina un producto específico del carrito"""
    try:
        # Aceptar tanto JSON como form data
        if request.is_json:
            data = request.get_json()
            producto_id = str(data.get('producto_id'))
        else:
            producto_id = str(request.form.get('id'))
        carrito = session.get('carrito', [])
        # Filtrar el producto a eliminar
        carrito_actualizado = [item for item in carrito if str(item['id']) != producto_id]
        session['carrito'] = carrito_actualizado
        session.modified = True
        # Calcular nuevo total
        total = sum(item['precio_unidad'] * item['cantidad'] for item in carrito_actualizado)
        # Si es AJAX, devolver JSON
        if request.is_json:
            return jsonify({
                'success': True,
                'mensaje': 'Producto eliminado del carrito',
                'total_venta': total,
                'total_items': len(carrito_actualizado)
            })
        else:
            flash('Producto eliminado del carrito', 'success')
            return redirect(url_for('carrito'))
    except Exception as e:
        print(f"Error en eliminar_del_carrito: {e}")
        if request.is_json:
            return jsonify({'error': 'Error al eliminar producto', 'success': False}), 500
        else:
            flash('Error al eliminar producto', 'danger')
            return redirect(url_for('carrito'))

@app.route('/vaciar_carrito', methods=['POST'])
def vaciar_carrito():
    """Vacía completamente el carrito de compras"""
    try:
        session['carrito'] = []
        session.modified = True
        if request.is_json or request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return jsonify({
                'success': True,
                'mensaje': 'Carrito vaciado correctamente'
            })
        else:
            flash('Carrito vaciado correctamente', 'success')
            return redirect(url_for('carrito'))
    except Exception as e:
        print(f"Error en vaciar_carrito: {e}")
        if request.is_json or request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return jsonify({'error': 'Error al vaciar carrito', 'success': False}), 500
        else:
            flash('Error al vaciar carrito', 'danger')
            return redirect(url_for('carrito'))

# ============================================================================ 
# PROCESO DE COMPRA 
# ============================================================================
@app.route('/finalizar_compra', methods=['POST'])
def finalizar_compra():
    telefono = request.form.get('telefono')
    nombre_completo = request.form.get('nombre_completo', session.get('nombre_usuario', ''))
    observaciones = request.form.get('observaciones', '')
    carrito = session.get('carrito', [])
    if not carrito:
        flash("El carrito está vacío.", "warning")
        return redirect(url_for('carrito'))

     # 🔹 Calcular subtotal, impuesto y total
    subtotal = sum(item['precio_unidad'] * item['cantidad'] for item in carrito)
    impuesto =  round(subtotal * 0.19, 2)  # IVA del 19% aplicado a todo
    total = subtotal + impuesto

    cursor = mysql.connection.cursor(MySQLdb.cursors.DictCursor)
    # Datos del usuario
    id_usuario = session.get('id')
    nombre = nombre_completo or session.get('nombre_usuario')
    correo = session.get('correo')
    estado = session.get('estado', 'activo')
    fecha_creacion = session.get('fecha_creacion')
    ultimo_acceso = session.get('ultimo_acceso')

    # Verificar si el cliente ya existe
    cursor.execute("SELECT id_cliente FROM clientes WHERE id_usuario = %s", (id_usuario,))
    cliente_existente = cursor.fetchone()
    if cliente_existente:
        id_cliente = cliente_existente['id_cliente']
        cursor.execute("UPDATE clientes SET telefono = %s WHERE id_cliente = %s", (telefono, id_cliente))
    else:
        cursor.execute("""
            INSERT INTO clientes (id_usuario, nombre_cli, correo, telefono, fecha_creacion, ultimo_acceso, estado) 
            VALUES (%s, %s, %s, %s, %s, %s, %s)
        """, (id_usuario, nombre, correo, telefono, fecha_creacion, ultimo_acceso, estado))
        mysql.connection.commit()
        id_cliente = cursor.lastrowid

    # Registrar venta
    fecha_venta = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    fecha_entrega = (datetime.now() + timedelta(days=1)).strftime('%Y-%m-%d')
    numero_pedido = f"PED-{int(datetime.now().timestamp())}"
    cursor.execute("""
        INSERT INTO ventas (fecha_venta, fecha_entrega, id_cliente, id_usuario, subtotal, impuesto, total_venta, numero_pedido, observaciones)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
    """, (fecha_venta, fecha_entrega, id_cliente, id_usuario, subtotal, impuesto, total, numero_pedido, observaciones))
    mysql.connection.commit()
    id_ventas = cursor.lastrowid

    # Registrar detalles de la venta y actualizar stock
    for item in carrito:
        id_producto = item['id']
        cantidad = item['cantidad']
        precio_unidad = item['precio_unidad']
        line_subtotal = precio_unidad * cantidad
        # Verificar stock antes de actualizar
        cursor.execute("SELECT stock FROM producto WHERE id_producto = %s", (id_producto,))
        producto = cursor.fetchone()
        if not producto or producto['stock'] < cantidad:
            mysql.connection.rollback()
            cursor.close()
            flash(f"Stock insuficiente para {item['nombre']}", "danger")
            return redirect(url_for('carrito'))
        cursor.execute("""
            INSERT INTO detalle_venta (id_ventas, id_producto, cantidad, precio_unidad, total_venta) 
            VALUES (%s, %s, %s, %s, %s)
        """, (id_ventas, id_producto, cantidad, precio_unidad, line_subtotal))
        # Actualizar stock
        cursor.execute("UPDATE producto SET stock = stock - %s WHERE id_producto = %s", (cantidad, id_producto))
    mysql.connection.commit()
    cursor.close()

 # ========================================================================
    # GENERAR FACTURA Y QR
    # ========================================================================
    try:
        # 🟢 Primero generamos el QR
        qr_data = (
            f"Pedido: {numero_pedido}\n"
            f"Cliente: {nombre}\n"
            f"Fecha de entrega: {(datetime.strptime(fecha_entrega, '%Y-%m-%d')).strftime('%d/%m/%Y')}\n"
            f"Total a pagar: ${total:,.0f}\n"
            f"Tu pedido estará listo para retirar ese día."
        )

        img = qrcode.make(qr_data)
        buf = BytesIO()
        img.save(buf, format="PNG")
        qr_base64 = base64.b64encode(buf.getvalue()).decode()

        # 🧾 Renderizar HTML con QR incluido
        rendered = render_template(
            'factura.html', 
            numero_pedido=numero_pedido, 
            nombre=nombre, 
            correo=correo, 
            telefono=telefono, 
            observaciones=observaciones, 
            carrito=carrito, 
            subtotal=subtotal,
            impuesto=impuesto,
            total=total,
            qr=qr_base64  # 🔹 Se pasa aquí para que aparezca en el PDF
        )

        css_path = os.path.join(app.root_path, 'static', 'css', 'factura.css')
        pdf_bytes = HTML(string=rendered, base_url=request.base_url).write_pdf(stylesheets=[CSS(css_path)])

        # ====================================================================
        # ENVIAR CORREO CON FACTURA Y QR
        # ====================================================================
        asunto = f"Factura de tu pedido {numero_pedido}"
        cuerpo = f"""
        <h2>Hola {nombre},</h2>
        <p>Adjunto encontrarás la factura de tu pedido <strong>{numero_pedido}</strong>.</p>
        <p><strong>Fecha de entrega:</strong> {fecha_entrega}</p>
        <p><strong>Total a pagar:</strong> ${total:,.0f}</p>
        <br>
        <p>Gracias por comprar con nosotros.</p>
        <p>Granja CBC</p>
        """

        adjuntos = [(f"Factura_{numero_pedido}.pdf", "application/pdf", pdf_bytes)]
        enviar_email(correo, asunto, cuerpo, adjuntos=adjuntos)

    except Exception as e:
        print(f"Error generando factura/QR: {e}")
        qr_base64 = ""

    # Vaciar carrito
    session['carrito'] = []
    session.modified = True

    flash("Compra realizada con éxito. Factura enviada al correo.", "success")
    return render_template(
        'confirmacion.html', 
        numero_pedido=numero_pedido, 
        nombre=nombre, 
        correo=correo, 
        telefono=telefono, 
        total=total, 
        fecha_entrega=fecha_entrega,
        qr=qr_base64
    )
# ============================================================================ 
# HISTORIAL DE COMPRAS 
# ============================================================================
@app.route('/historial_compras')
def historial_compras():
    if 'loggedin' not in session:
        flash('Debes iniciar sesión para ver tu historial.', 'warning')
        return redirect(url_for('login'))
    id_usuario = session['id']
    cursor = mysql.connection.cursor(MySQLdb.cursors.DictCursor)
    cursor.execute("""
        SELECT v.numero_pedido, v.fecha_venta, v.subtotal, v.impuesto, v.total_venta
        FROM ventas v 
        WHERE v.id_usuario = %s 
        ORDER BY v.fecha_venta DESC
    """, (id_usuario,))
    pedidos = cursor.fetchall()
    cursor.close()
    return render_template('historial_compras.html', pedidos=pedidos)

@app.route('/ver_factura/<numero_pedido>')
def ver_factura(numero_pedido):
    from_administrador = request.args.get('from_administrador', None)
    cursor = mysql.connection.cursor(MySQLdb.cursors.DictCursor)
    cursor.execute("""
        SELECT v.numero_pedido, v.fecha_venta, v.total_venta, v.subtotal AS venta_subtotal, v.impuesto AS venta_impuesto,
               c.nombre_cli, c.correo
        FROM ventas v
        INNER JOIN clientes c ON v.id_cliente = c.id_cliente
        WHERE v.numero_pedido = %s
    """, (numero_pedido,))
    venta = cursor.fetchone()
    if not venta:
        flash("Factura no encontrada.", "error")
        return redirect(url_for('historial_compras'))

    cursor.execute("""
        SELECT p.nombre, dv.cantidad, dv.precio_unidad
        FROM detalle_venta dv
        INNER JOIN producto p ON dv.id_producto = p.id_producto
        INNER JOIN ventas v ON dv.id_ventas = v.id_ventas
        WHERE v.numero_pedido = %s
    """, (numero_pedido,))
    detalles = cursor.fetchall()

    cursor.close()

    # Calcular subtotal desde detalles (por seguridad)
    subtotal_calc = sum(d['cantidad'] * d['precio_unidad'] for d in detalles)
    impuesto_calc = round(subtotal_calc * Decimal('0.19'), 2)
    total_calc = venta.get('total_venta') or (subtotal_calc + impuesto_calc)

    # generar QR (como antes)
    fecha_venta = datetime.strptime(str(venta['fecha_venta']), "%Y-%m-%d %H:%M:%S")
    fecha_entrega = (fecha_venta + timedelta(days=1)).strftime("%d/%m/%Y")
    qr_data = (
        f"Pedido: {venta['numero_pedido']}\n"
        f"Cliente: {venta['nombre_cli']}\n"
        f"Fecha de entrega: {fecha_entrega}\n"
        f"Total a pagar: ${total_calc:,.0f}\n"
    )
    img = qrcode.make(qr_data)
    buf = BytesIO()
    img.save(buf)
    qr_base64 = base64.b64encode(buf.getvalue()).decode()

    return render_template(
        'factura.html',
        numero_pedido=venta['numero_pedido'],
        nombre=venta['nombre_cli'],
        correo=venta['correo'],
        carrito=detalles,
        subtotal=subtotal_calc,
        impuesto=impuesto_calc,
        total=total_calc,
        from_administrador=from_administrador,
        qr=qr_base64
    )
# ============================================================================ 
# SISTEMA PQRS (Peticiones, Quejas, Reclamos y Sugerencias)
# ============================================================================
@app.route('/pqrs', methods=['GET', 'POST'])
def pqrs():
    """ Formulario público para que los usuarios envíen PQRS. """
    if request.method == 'POST':
        try:
            nombre = request.form.get('nombre')
            correo = request.form.get('correo')
            telefono = request.form.get('telefono', '')
            tipo_pqrs = request.form.get('tipo_pqrs')
            asunto = request.form.get('asunto')
            mensaje = request.form.get('mensaje')

            cursor = mysql.connection.cursor()
            cursor.execute("""
                INSERT INTO pqrs (nombre, correo, telefono, tipo_pqrs, asunto, mensaje, fecha_creacion, estado)
                VALUES (%s, %s, %s, %s, %s, %s, NOW(), 'pendiente')
            """, (nombre, correo, telefono, tipo_pqrs, asunto, mensaje))
            mysql.connection.commit()
            id_pqrs = cursor.lastrowid
            cursor.close()

            cuerpo_usuario = """
                <h2>Hemos recibido tu {0}</h2>
                <p>Hola {1},</p>
                <p>Gracias por contactarnos. Hemos recibido tu solicitud con el número de referencia: <strong>PQRS-{2}</strong></p>
                <p><strong>Asunto:</strong> {3}</p>
                <p>Nuestro equipo la revisará y te responderá a la brevedad posible.</p>
                <br>
                <p>Saludos,<br>Equipo Granja CBC</p>
            """.format(tipo_pqrs.upper(), nombre, id_pqrs, asunto)
            enviar_email(correo, "Confirmación de {0} - Granja CBC".format(tipo_pqrs.upper()), cuerpo_usuario)

            cuerpo_admin = """
                <h2>Nueva {0} recibida</h2>
                <p><strong>ID:</strong> PQRS-{1}</p>
                <p><strong>Nombre:</strong> {2}</p>
                <p><strong>Correo:</strong> {3}</p>
                <p><strong>Teléfono:</strong> {4}</p>
                <p><strong>Tipo:</strong> {5}</p>
                <p><strong>Asunto:</strong> {6}</p>
                <p><strong>Mensaje:</strong></p>
                <p>{7}</p>
                <br>
                <p>Puedes responder desde el panel de administración.</p>
            """.format(tipo_pqrs.upper(), id_pqrs, nombre, correo, telefono, tipo_pqrs, asunto, mensaje)
            enviar_email('yuli2002003@gmail.com', "Nueva {0} - PQRS-{1}".format(tipo_pqrs.upper(), id_pqrs), cuerpo_admin)

            flash('Tu solicitud ha sido enviada exitosamente. Recibirás una respuesta pronto.', 'success')
            return redirect(url_for('pqrs'))
        except Exception as e:
            mysql.connection.rollback()
            flash('Error al enviar la solicitud: {0}'.format(str(e)), 'danger')
            return render_template('pqrs.html')
    return render_template('pqrs.html')

# ============================================================================ 
# PANEL ADMIN 
# ============================================================================
@app.route('/administrador')
@admin_login_required
def administrador():
    cursor = mysql.connection.cursor(MySQLdb.cursors.DictCursor)
    try:
        # Clientes
        cursor.execute("""SELECT id_cliente, id_usuario, nombre_cli, correo, observacion, fecha_suspension, fecha_reactivacion, estado FROM clientes ORDER BY id_cliente DESC""")
        clientes = cursor.fetchall() or []

        # Productos con categoría
        cursor.execute("""SELECT p.*, c.nombre_cat FROM producto p LEFT JOIN categoria c ON p.id_categoria = c.id_categoria ORDER BY p.id_producto DESC""")
        productos = cursor.fetchall() or []

        # Categorías
        cursor.execute("SELECT * FROM categoria ORDER BY id_categoria ASC")
        categorias = cursor.fetchall() or []

        # Usuarios
        cursor.execute("""SELECT id_usuario, nombre_usuario, correo, fecha_creacion, estado, usuario_rol FROM usuarios""")
        usuarios = cursor.fetchall() or []

        # Ranking top ventas (historial)
        historial = []
        try:
            cursor.execute("""
                SELECT p.nombre, p.unidad, SUM(dv.cantidad) AS cantidad_vendida
                FROM producto p
                JOIN detalle_venta dv ON p.id_producto = dv.id_producto
                GROUP BY p.id_producto, p.nombre, p.unidad
                ORDER BY cantidad_vendida DESC LIMIT 10
            """)
            historial = cursor.fetchall() or []
        except Exception as e:
            print("Error ranking:", e)
            historial = []

        # PQRS
        cursor.execute("SELECT * FROM pqrs ORDER BY fecha_creacion DESC")
        pqrs_list = cursor.fetchall() or []

        # Alertas de vencimiento (<= 7 días)
        alertas = []
        hoy = datetime.now().date()
        for p in productos:
            fv = p.get('fecha_vencimiento')
            if fv:
                if isinstance(fv, datetime):
                    fv_date = fv.date()
                else:
                    try:
                        fv_date = datetime.strptime(str(fv), '%Y-%m-%d').date()
                    except Exception:
                        try:
                            fv_date = datetime.strptime(str(fv), '%Y-%m-%d %H:%M:%S').date()
                        except Exception:
                            fv_date = None
                if fv_date:
                    dias = (fv_date - hoy).days
                    if dias <= 7:
                        estado = 'VENCIDO' if dias < 0 else 'POR VENCER'
                        alertas.append({'nombre': p.get('nombre'), 'fecha': fv_date.strftime('%Y-%m-%d'), 'dias_restantes': dias, 'estado': estado})

        # Ventas diarias
        ventas_diarias = []
        try:
            cursor.execute("""
                SELECT DATE(fecha_venta) AS fecha, IFNULL(SUM(total_venta),0) AS total
                FROM ventas WHERE estado != 'anulada'
                GROUP BY DATE(fecha_venta) ORDER BY fecha ASC
            """)
            raw = cursor.fetchall() or []
            for r in raw:
                fecha = r.get('fecha')
                total = r.get('total') or 0
                fecha_s = fecha.strftime('%Y-%m-%d') if hasattr(fecha, 'strftime') else str(fecha)
                ventas_diarias.append({'fecha': fecha_s, 'total': float(total)})
        except Exception as e:
            print("Error ventas_diarias:", e)
            ventas_diarias = []

        # Facturación por cliente
        facturacion_clientes = []
        try:
            cursor.execute("""
                SELECT v.id_cliente, COALESCE(c.nombre_cli, CONCAT('Cliente ', v.id_cliente)) AS cliente, COALESCE(c.correo, '') AS email, IFNULL(SUM(v.total_venta),0) AS total
                FROM ventas v
                LEFT JOIN clientes c ON v.id_cliente = c.id_cliente
                GROUP BY v.id_cliente, c.nombre_cli, c.correo
                ORDER BY total DESC
            """)
            rawf = cursor.fetchall() or []
            for r in rawf:
                facturacion_clientes.append({'cliente': r.get('cliente'), 'email': r.get('email') or '', 'total': float(r.get('total') or 0)})
        except Exception as e:
            print("Error facturacion_clientes:", e)
            facturacion_clientes = []

        # Productos más vendidos
        productos_vendidos_clean = []
        try:
            cursor.execute("""
                SELECT p.id_producto, p.nombre AS producto, SUM(dv.cantidad) AS total_vendido, DATE(v.fecha_venta) AS fecha
                FROM detalle_venta dv
                JOIN producto p ON dv.id_producto = p.id_producto
                JOIN ventas v ON dv.id_ventas = v.id_ventas
                GROUP BY p.id_producto, producto, fecha
                ORDER BY fecha DESC, total_vendido DESC LIMIT 10
            """)
            productos_vendidos = cursor.fetchall()
            productos_vendidos_clean = [{'id_producto': r['id_producto'], 'producto': r['producto'], 'total_vendido': float(r['total_vendido'] or 0), 'fecha': r['fecha'].strftime('%Y-%m-%d') if hasattr(r['fecha'], 'strftime') else str(r['fecha'])} for r in productos_vendidos]
        except Exception as e:
            print("Error productos_vendidos:", e)
            productos_vendidos_clean = []

        # Historial de facturas
        cursor.execute("""
            SELECT v.numero_pedido, v.fecha_venta, v.total_venta, c.nombre_cli, c.correo
            FROM ventas v
            LEFT JOIN clientes c ON v.id_cliente = c.id_cliente
            ORDER BY v.fecha_venta DESC
        """)
        facturas = cursor.fetchall() or []

    finally:
        cursor.close()

    return render_template('admin_panel.html', 
                           productos=productos, 
                           categorias=categorias, 
                           usuarios=usuarios, 
                           historial=historial, 
                           alertas=alertas, 
                           pqrs_list=pqrs_list, 
                           ventas_diarias=ventas_diarias, 
                           facturacion_clientes=facturacion_clientes,
                           productos_vendidos=productos_vendidos_clean, 
                           facturas=facturas,
                           clientes=clientes)
    
## SUSPENDER CLIENTE

@app.route('/suspension')
@admin_login_required
def suspension():
    cursor = mysql.connection.cursor(MySQLdb.cursors.DictCursor)
    cursor.execute("""
        SELECT id_cliente, id_usuario, nombre_cli, correo, observacion, 
               fecha_suspension, fecha_reactivacion, estado 
        FROM clientes
        ORDER BY id_cliente DESC
    """)
    clientes = cursor.fetchall()
    cursor.close()
    return render_template('admin/suspension.html', clientes=clientes)

@app.route('/suspender_cliente/<int:id_cliente>', methods=['POST'])
def suspender_cliente(id_cliente):
    cursor = mysql.connection.cursor(MySQLdb.cursors.DictCursor)

    # Captura observación desde el formulario
    observacion = request.form['observacion']
    fecha_suspension = datetime.now()
    fecha_reactivacion = fecha_suspension + timedelta(minutes=1)  # 🔄 Reactiva en 1 minuto

    # Actualiza cliente
    cursor.execute("""
        UPDATE clientes 
        SET observacion=%s, fecha_suspension=%s, fecha_reactivacion=%s, estado='suspendido' 
        WHERE id_cliente=%s
    """, (observacion, fecha_suspension, fecha_reactivacion, id_cliente))
    mysql.connection.commit()

    # Enviar correo al cliente
    cursor.execute("SELECT correo, nombre_cli FROM clientes WHERE id_cliente=%s", (id_cliente,))
    cliente = cursor.fetchone()
    if cliente:
        correo_cliente = cliente['correo']
        nombre = cliente['nombre_cli']

        asunto = "Cuenta suspendida temporalmente"
        cuerpo = f"""
        Hola {nombre},<br><br>
        Tu cuenta ha sido suspendida por el siguiente motivo:<br>
        <b>{observacion}</b><br><br>
        Tu cuenta se reactivará automáticamente el {fecha_reactivacion.strftime('%Y-%m-%d %H:%M:%S')}.<br><br>
        si cree que esto es un error, por favor contáctanos al vitrisena@gmail.com, con gusto lo atendemos .<br><br>
        Gracias por tu comprensión.
        """
        enviar_email(correo_cliente, asunto, cuerpo)

    flash("Cliente suspendido correctamente.", "success")
    return redirect(url_for('administrador'))

@app.before_request
def verificar_reactivaciones():
    cursor = mysql.connection.cursor(MySQLdb.cursors.DictCursor)
    cursor.execute("""
        UPDATE clientes 
        SET estado='activo', observacion=NULL, fecha_suspension=NULL, fecha_reactivacion=NULL 
        WHERE estado='suspendido' AND fecha_reactivacion <= NOW()
    """)
    mysql.connection.commit()



# ============================================================================ 
# CRUD Productos (POST endpoints)
# ============================================================================
@app.route('/admin/agregar_producto', methods=['POST'])
@admin_login_required
def agregar_producto():
    try:
        nombre = request.form.get('nombre', '').strip()
        descripcion = request.form.get('descripcion', '').strip()
        unidad = request.form.get('unidad', '').strip() or 'unidad'
        try: precio_unidad = float(request.form.get('precio_unidad') or 0)
        except Exception: precio_unidad = 0.0
        try: stock = int(request.form.get('stock') or 0)
        except Exception: stock = 0
        try: id_categoria = int(request.form.get('id_categoria') or 0)
        except Exception: id_categoria = 0
        fecha_vencimiento = request.form.get('fecha_vencimiento') or None
        precio_oferta = request.form.get('precio_oferta') or None
        en_oferta = 1 if request.form.get('en_oferta') in ('on','1') else 0
        imagen_url = request.form.get('imagen_url') or None

        cur = mysql.connection.cursor()
        cur.execute("""
            INSERT INTO producto (nombre, descripcion, unidad, precio_unidad, precio_oferta, en_oferta, id_categoria, fecha_vencimiento, imagen_url, estado, stock)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
        """, (nombre, descripcion, unidad, precio_unidad, precio_oferta, en_oferta, id_categoria, fecha_vencimiento, imagen_url, 'disponible', stock))
        mysql.connection.commit()
        cur.close()
        flash('Producto agregado con éxito.', 'success')
    except Exception as e:
        mysql.connection.rollback()
        flash(f'Error al agregar producto: {e}', 'danger')
    return redirect(url_for('administrador'))

@app.route('/admin/productos/editar/<int:id_producto>', methods=['POST'])
@admin_login_required
def editar_producto(id_producto):
    try:
        nombre = request.form.get('nombre', '').strip()
        descripcion = request.form.get('descripcion', '').strip()
        unidad = request.form.get('unidad', '').strip() or 'unidad'
        try: precio_unidad = float(request.form.get('precio_unidad') or 0)
        except Exception: precio_unidad = 0.0
        try: stock = int(request.form.get('stock') or 0)
        except Exception: stock = 0
        try: id_categoria = int(request.form.get('id_categoria') or 0)
        except Exception: id_categoria = 0
        fecha_vencimiento = request.form.get('fecha_vencimiento') or None
        precio_oferta = request.form.get('precio_oferta') or None
        en_oferta = 1 if request.form.get('en_oferta') in ('on','1') else 0
        imagen_url = request.form.get('imagen_url') or None

        cur = mysql.connection.cursor()
        cur.execute("""
            UPDATE producto
            SET nombre=%s, descripcion=%s, unidad=%s, precio_unidad=%s, stock=%s, id_categoria=%s, fecha_vencimiento=%s, precio_oferta=%s, en_oferta=%s, imagen_url=%s
            WHERE id_producto=%s
        """, (nombre, descripcion, unidad, precio_unidad, stock, id_categoria, fecha_vencimiento, precio_oferta, en_oferta, imagen_url, id_producto))
        mysql.connection.commit()
        cur.close()
        flash('Producto actualizado con éxito.', 'success')
    except Exception as e:
        mysql.connection.rollback()
        flash(f'Error al actualizar producto: {e}', 'danger')
    return redirect(url_for('administrador'))

@app.route('/admin/eliminar_producto/<int:id_producto>', methods=['POST'])
@admin_login_required
def eliminar_producto(id_producto):
    try:
        cur = mysql.connection.cursor()
        cur.execute("DELETE FROM producto WHERE id_producto=%s", (id_producto,))
        mysql.connection.commit()
        cur.close()
        flash('Producto eliminado con éxito.', 'success')
    except Exception as e:
        mysql.connection.rollback()
        flash(f'Error al eliminar producto: {e}', 'danger')
    return redirect(url_for('administrador'))

# ============================================================================ 
# ENTRADA Y SALIDA DE PRODUCTOS
# ============================================================================
@app.route('/entrada_producto', methods=['POST'])
def entrada_producto():
    try:
        id_producto = request.form.get('id_producto')
        cantidad = request.form.get('cantidad')
        observacion = request.form.get('observacion', '')
        usuario = session.get('id', 1)

        if not id_producto or not cantidad:
            flash('Datos incompletos para entrada', 'danger')
            return redirect(url_for('administrador'))
        cantidad = int(cantidad)
        if cantidad <= 0:
            flash('La cantidad debe ser mayor a 0', 'danger')
            return redirect(url_for('administrador'))

        cur = mysql.connection.cursor()
        cur.execute(
            "INSERT INTO entrada_producto (id_producto, cantidad_producto, fecha_entrada, usuario_registro) VALUES (%s, %s, NOW(), %s)",
            (id_producto, cantidad, usuario)
        )
        cur.execute(
            "UPDATE producto SET stock = stock + %s WHERE id_producto = %s",
            (cantidad, id_producto)
        )
        mysql.connection.commit()
        cur.close()
        flash(f'Entrada registrada: +{cantidad} unidades (producto #{id_producto})', 'success')
        return redirect(url_for('administrador'))
    except MySQLdbError as e:
        flash('Error en la base de datos al registrar entrada', 'danger')
        print("DB error entrada_producto:", e)
        mysql.connection.rollback()
        return redirect(url_for('administrador'))
    except Exception as e:
        flash('Error inesperado al registrar entrada', 'danger')
        print("Error entrada_producto:", e)
        return redirect(url_for('administrador'))

@app.route('/salida_producto', methods=['POST'])
def salida_producto():
    try:
        id_producto = request.form.get('id_producto')
        cantidad = request.form.get('cantidad')
        observacion = request.form.get('observacion', '')
        usuario = session.get('id', 1)

        if not id_producto or not cantidad:
            flash('Datos incompletos para salida', 'danger')
            return redirect(url_for('administrador'))
        cantidad = int(cantidad)
        if cantidad <= 0:
            flash('La cantidad debe ser mayor a 0', 'danger')
            return redirect(url_for('administrador'))

        cur = mysql.connection.cursor()
        cur.execute("SELECT stock FROM producto WHERE id_producto = %s FOR UPDATE", (id_producto,))
        row = cur.fetchone()
        if not row:
            cur.close()
            flash('Producto no encontrado', 'danger')
            return redirect(url_for('administrador'))

        stock_actual = int(row[0])
        if cantidad > stock_actual:
            cur.close()
            flash(f'Stock insuficiente. Stock actual: {stock_actual}', 'danger')
            return redirect(url_for('administrador'))

        cur.execute(
            "INSERT INTO salida_producto (id_producto, cantidad_vendida, cantidad_vencida, usuario_regist_salida) VALUES (%s, %s, %s, %s)",
            (id_producto, cantidad, 0, usuario)
        )
        cur.execute(
            "UPDATE producto SET stock = stock - %s WHERE id_producto = %s",
            (cantidad, id_producto)
        )
        mysql.connection.commit()
        cur.close()
        flash(f'Salida registrada: -{cantidad} unidades (producto #{id_producto})', 'success')
        return redirect(url_for('administrador'))
    except MySQLdbError as e:
        flash('Error en la base de datos al registrar salida', 'danger')
        print("DB error salida_producto:", e)
        mysql.connection.rollback()
        return redirect(url_for('administrador'))
    except Exception as e:
        flash('Error inesperado al registrar salida', 'danger')
        print("Error salida_producto:", e)
        return redirect(url_for('administrador'))

# ============================================================================ 
# GESTIÓN PQRS (ADMIN)
# ============================================================================
@app.route('/admin/responder_pqrs/<int:id_pqrs>', methods=['POST'])
@admin_login_required
def responder_pqrs(id_pqrs):
    try:
        respuesta = request.form.get('respuesta','').strip()
        cur = mysql.connection.cursor(MySQLdb.cursors.DictCursor)
        cur.execute("SELECT * FROM pqrs WHERE id_pqrs=%s", (id_pqrs,))
        pqrs = cur.fetchone()
        if not pqrs:
            flash('PQRS no encontrado.', 'danger')
            return redirect(url_for('administrador'))
        cur.execute("UPDATE pqrs SET estado=%s, respuesta=%s, fecha_respuesta=NOW() WHERE id_pqrs=%s",
                    ('respondido', respuesta, id_pqrs))
        mysql.connection.commit()
        cur.close()
        enviar_email(pqrs.get('correo'), f"Respuesta PQRS-{id_pqrs}", respuesta)
        flash('Respuesta enviada.', 'success')
    except Exception as e:
        mysql.connection.rollback()
        flash(f'Error al responder PQRS: {e}', 'danger')
    return redirect(url_for('administrador'))

@app.route('/admin/cambiar_estado_pqrs/<int:id_pqrs>/<nuevo_estado>', methods=['POST'])
@admin_login_required
def cambiar_estado_pqrs(id_pqrs, nuevo_estado):
    try:
        cur = mysql.connection.cursor()
        cur.execute("UPDATE pqrs SET estado=%s WHERE id_pqrs=%s", (nuevo_estado, id_pqrs))
        mysql.connection.commit()
        cur.close()
        flash('Estado actualizado.', 'success')
    except Exception as e:
        mysql.connection.rollback()
        flash(f'Error al cambiar estado: {e}', 'danger')
    return redirect(url_for('administrador'))


# ============================================================================ 
# CLIENTES
# ============================================================================
@app.route('/clientes')
@admin_login_required
def listar_clientes():
    cur = mysql.connection.cursor(MySQLdb.cursors.DictCursor)
    try:
        cur.execute("SELECT * FROM clientes ORDER BY id_cliente DESC")
        clientes = cur.fetchall() or []
    finally:
        cur.close()
    return render_template('clientes.html', clientes=clientes)

# ============================================================================ 
# LOGOUT ADMIN
# ============================================================================
@app.route('/administrador_logout')
def administrador_logout():
    session.pop('is_administrador', None)
    flash('Has cerrado sesión del panel de administrador.', 'info')
    try:
        return redirect(url_for('home'))
    except Exception:
        return redirect(url_for('home'))



# ============================================================================
# EJECUTAR APLICACIÓN
# ============================================================================
if __name__ == '__main__':
    app.run(debug=True)