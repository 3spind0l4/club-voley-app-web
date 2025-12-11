# app.py - VERSIÓN FINAL SIN EMOJIS - Diego Espindola 4°C
from flask import Flask, render_template, request, redirect, url_for, session, flash
import sqlite3
import os
from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = "diego-espindola-4c-2025-club-voley"

# ====================== BASE DE DATOS ======================
def get_db_path():
    """Retorna la ruta correcta de la base de datos"""
    if os.environ.get('RENDER'):
        # En Render: usar /tmp/ que tiene permisos de escritura
        db_path = '/tmp/club_voley.db'
    else:
        # En local: usar carpeta instance
        db_path = os.path.join(os.getcwd(), 'instance', 'club_voley.db')
    
    # Asegurar que el directorio exista
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    return db_path

def get_db_connection():
    """Crea y retorna una conexión a la base de datos"""
    conn = sqlite3.connect(get_db_path())
    conn.row_factory = sqlite3.Row
    
    # VERIFICAR SI LAS TABLAS EXISTEN
    try:
        conn.execute("SELECT 1 FROM usuarios LIMIT 1")
    except sqlite3.OperationalError:
        # Las tablas no existen, crearlas
        print("Tablas no encontradas. Creando...")
        create_tables(conn)
        create_sample_data(conn)
    
    return conn

def create_tables(conn):
    """Crea todas las tablas necesarias"""
    conn.executescript('''
        CREATE TABLE IF NOT EXISTS usuarios (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            tipo TEXT NOT NULL CHECK(tipo IN ('jugador', 'admin'))
        );

        CREATE TABLE IF NOT EXISTS jugadores (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            usuario_id INTEGER UNIQUE NOT NULL,
            nombre TEXT NOT NULL,
            apellido TEXT NOT NULL,
            telefono TEXT,
            posicion TEXT,
            categoria TEXT,
            FOREIGN KEY (usuario_id) REFERENCES usuarios (id)
        );

        CREATE TABLE IF NOT EXISTS pagos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            jugador_id INTEGER NOT NULL,
            mes TEXT NOT NULL,
            pagado INTEGER DEFAULT 0,
            validado INTEGER DEFAULT 0,
            fecha_confirmacion TIMESTAMP,
            UNIQUE(jugador_id, mes)
        );

        CREATE TABLE IF NOT EXISTS entrenamientos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            fecha TEXT NOT NULL,
            horario TEXT NOT NULL,
            lugar TEXT
        );

        CREATE TABLE IF NOT EXISTS asistencias (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            entrenamiento_id INTEGER NOT NULL,
            jugador_id INTEGER NOT NULL,
            voy INTEGER DEFAULT 0,
            UNIQUE(entrenamiento_id, jugador_id)
        );
    ''')
    conn.commit()
    print("Tablas creadas correctamente")

def create_sample_data(conn):
    """Crea datos de prueba"""
    try:
        # Usuarios de prueba
        conn.execute("INSERT OR IGNORE INTO usuarios (email, password_hash, tipo) VALUES (?, ?, ?)",
                    ('admin@club.com', generate_password_hash('admin123'), 'admin'))
        
        conn.execute("INSERT OR IGNORE INTO usuarios (email, password_hash, tipo) VALUES (?, ?, ?)",
                    ('jugador@club.com', generate_password_hash('123456'), 'jugador'))
        
        # Datos del jugador
        conn.execute('''
            INSERT OR IGNORE INTO jugadores 
            (usuario_id, nombre, apellido, telefono, posicion, categoria)
            SELECT id, 'Lucia', 'Gomez', '1122334455', 'Armadora', 'Mayores'
            FROM usuarios WHERE email = 'jugador@club.com'
        ''')
        
        conn.commit()
        print("Datos de prueba creados")
        
    except Exception as e:
        print(f"Error al crear datos: {e}")

# ====================== RUTAS ======================
@app.route('/')
def index():
    if 'user_id' in session:
        return redirect('/dashboard')
    return render_template('login.html')

@app.route('/login', methods=['POST'])
def login():
    email = request.form.get('email', '').strip().lower()
    password = request.form.get('password', '')
    
    conn = get_db_connection()
    user = conn.execute('SELECT * FROM usuarios WHERE email = ?', (email,)).fetchone()
    conn.close()
    
    if user and check_password_hash(user['password_hash'], password):
        session['user_id'] = user['id']
        session['tipo'] = user['tipo']
        session['email'] = user['email']
        flash('Bienvenido/a!', 'success')
        return redirect('/dashboard')
    else:
        flash('Email o contrasena incorrectos', 'error')
        return redirect('/')

@app.route('/logout')
def logout():
    session.clear()
    flash('Sesion cerrada correctamente', 'info')
    return redirect('/')

@app.route('/dashboard')
def dashboard():
    if 'user_id' not in session:
        return redirect('/')
    
    conn = get_db_connection()
    
    jugador = conn.execute('''
        SELECT j.*, u.email 
        FROM jugadores j 
        JOIN usuarios u ON j.usuario_id = u.id 
        WHERE j.usuario_id = ?
    ''', (session['user_id'],)).fetchone()
    
    mes_actual = datetime.now().strftime('%Y-%m')
    pago_mes = None
    
    if jugador:
        pago_mes = conn.execute('''
            SELECT * FROM pagos 
            WHERE jugador_id = ? AND mes = ?
        ''', (jugador['id'], mes_actual)).fetchone()
    
    entrenamientos = conn.execute('''
        SELECT * FROM entrenamientos 
        ORDER BY fecha ASC 
        LIMIT 3
    ''').fetchall()
    
    conn.close()
    
    return render_template('dashboard.html', 
                         jugador=jugador, 
                         pago_mes=pago_mes, 
                         entrenamientos=entrenamientos,
                         mes_actual=mes_actual)

@app.route('/pagos')
def pagos():
    if 'user_id' not in session:
        return redirect('/')
    
    conn = get_db_connection()
    jugador = conn.execute('SELECT id FROM jugadores WHERE usuario_id = ?', 
                          (session['user_id'],)).fetchone()
    
    pagos_lista = []
    if jugador:
        pagos_lista = conn.execute('''
            SELECT *, 
                   substr(mes, 6, 2) || '/' || substr(mes, 1, 4) as mes_formateado
            FROM pagos 
            WHERE jugador_id = ? 
            ORDER BY mes DESC
        ''', (jugador['id'],)).fetchall()
    
    conn.close()
    return render_template('pagos.html', pagos=pagos_lista)

@app.route('/confirmar_pago/<mes>', methods=['POST'])
def confirmar_pago(mes):
    if 'user_id' not in session:
        return redirect('/')
    
    conn = get_db_connection()
    jugador = conn.execute('SELECT id FROM jugadores WHERE usuario_id = ?', 
                          (session['user_id'],)).fetchone()
    
    if jugador:
        conn.execute('''
            INSERT OR REPLACE INTO pagos 
            (jugador_id, mes, pagado, fecha_confirmacion) 
            VALUES (?, ?, 1, ?)
        ''', (jugador['id'], mes, datetime.now()))
        conn.commit()
        flash(f'Pago confirmado para {mes}', 'success')
    
    conn.close()
    return redirect('/pagos')

@app.route('/admin/pagos')
def admin_pagos():
    if session.get('tipo') != 'admin':
        return redirect('/')
    
    conn = get_db_connection()
    pagos_lista = conn.execute('''
        SELECT p.*, j.nombre, j.apellido, 
               substr(p.mes, 6, 2) || '/' || substr(p.mes, 1, 4) as mes_formateado
        FROM pagos p
        JOIN jugadores j ON p.jugador_id = j.id
        WHERE p.pagado = 1
        ORDER BY p.mes DESC
    ''').fetchall()
    
    conn.close()
    return render_template('admin_pagos.html', pagos=pagos_lista)

@app.route('/validar/<int:pago_id>')
def validar_pago(pago_id):
    if session.get('tipo') != 'admin':
        return redirect('/')
    
    conn = get_db_connection()
    conn.execute('UPDATE pagos SET validado = 1 WHERE id = ?', (pago_id,))
    conn.commit()
    conn.close()
    
    flash('Pago validado correctamente', 'success')
    return redirect('/admin/pagos')

@app.route('/entrenamientos')
def entrenamientos():
    if 'user_id' not in session:
        return redirect('/')
    
    conn = get_db_connection()
    
    entrenamientos_lista = conn.execute('''
        SELECT * FROM entrenamientos 
        ORDER BY fecha DESC
    ''').fetchall()
    
    if session['tipo'] == 'admin':
        conn.close()
        return render_template('admin_entrenamientos.html', 
                             entrenamientos=entrenamientos_lista)
    
    jugador = conn.execute('SELECT id FROM jugadores WHERE usuario_id = ?', 
                          (session['user_id'],)).fetchone()
    
    asistencias_dict = {}
    if jugador:
        asistencias = conn.execute('''
            SELECT entrenamiento_id, voy 
            FROM asistencias 
            WHERE jugador_id = ?
        ''', (jugador['id'],)).fetchall()
        
        for a in asistencias:
            asistencias_dict[a['entrenamiento_id']] = a['voy']
    
    conn.close()
    
    return render_template('entrenamientos.html', 
                         entrenamientos=entrenamientos_lista,
                         asistencias=asistencias_dict)

@app.route('/nuevo_entrenamiento', methods=['POST'])
def nuevo_entrenamiento():
    if session.get('tipo') != 'admin':
        return redirect('/')
    
    fecha = request.form.get('fecha')
    horario = request.form.get('horario')
    lugar = request.form.get('lugar', 'Cancha Central')
    
    if not fecha or not horario:
        flash('Fecha y horario son obligatorios', 'error')
        return redirect('/entrenamientos')
    
    conn = get_db_connection()
    conn.execute('INSERT INTO entrenamientos (fecha, horario, lugar) VALUES (?, ?, ?)', 
                 (fecha, horario, lugar))
    conn.commit()
    conn.close()
    
    flash('Entrenamiento creado correctamente', 'success')
    return redirect('/entrenamientos')

@app.route('/asistir/<int:entrenamiento_id>', methods=['POST'])
def asistir(entrenamiento_id):
    if 'user_id' not in session:
        return redirect('/')
    
    conn = get_db_connection()
    jugador = conn.execute('SELECT id FROM jugadores WHERE usuario_id = ?', 
                          (session['user_id'],)).fetchone()
    
    if jugador:
        conn.execute('''
            INSERT OR REPLACE INTO asistencias 
            (entrenamiento_id, jugador_id, voy) 
            VALUES (?, ?, 1)
        ''', (entrenamiento_id, jugador['id']))
        conn.commit()
        flash('Asistencia confirmada', 'success')
    
    conn.close()
    return redirect('/entrenamientos')

@app.route('/perfil')
def perfil():
    if 'user_id' not in session:
        return redirect('/')
    
    conn = get_db_connection()
    jugador = conn.execute('''
        SELECT j.*, u.email 
        FROM jugadores j 
        JOIN usuarios u ON j.usuario_id = u.id 
        WHERE j.usuario_id = ?
    ''', (session['user_id'],)).fetchone()
    
    conn.close()
    return render_template('perfil.html', jugador=jugador)

# ====================== INICIALIZACIÓN ======================
print("Iniciando aplicacion Club de Voley...")
print(f"Modo: {'RENDER' if os.environ.get('RENDER') else 'LOCAL'}")

# Crear conexión inicial para forzar creación de tablas
try:
    conn = sqlite3.connect(get_db_path())
    conn.row_factory = sqlite3.Row
    conn.execute("SELECT 1 FROM usuarios LIMIT 1")
    print("Base de datos ya existe")
    conn.close()
except sqlite3.OperationalError:
    print("Creando base de datos y tablas...")
    conn = sqlite3.connect(get_db_path())
    conn.row_factory = sqlite3.Row
    create_tables(conn)
    create_sample_data(conn)
    conn.close()

# ====================== EJECUCIÓN ======================
if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    debug_mode = not os.environ.get('RENDER')
    app.run(host='0.0.0.0', port=port, debug=debug_mode)