# app.py - VERSIÓN 100% FUNCIONAL - Diego Espindola 4°C
from flask import Flask, render_template, request, redirect, url_for, session, flash
import sqlite3
import os
from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = "diego-espindola-4c-2025"

# ====================== BASE DE DATOS ======================
def get_db_path():
    if os.environ.get('RENDER'):
        return '/opt/render/project/.data/club_voley.db'
    else:
        path = os.path.join(os.getcwd(), 'instance', 'club_voley.db')
        os.makedirs(os.path.dirname(path), exist_ok=True)
        return path

def get_db_connection():
    conn = sqlite3.connect(get_db_path())
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db_connection()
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

    # Usuarios de prueba
    conn.execute("INSERT OR IGNORE INTO usuarios (email, password_hash, tipo) VALUES (?, ?, ?)",
                 ('admin@club.com', generate_password_hash('admin123'), 'admin'))
    conn.execute("INSERT OR IGNORE INTO usuarios (email, password_hash, tipo) VALUES (?, ?, ?)",
                 ('jugador@club.com', generate_password_hash('123456'), 'jugador'))

    # Jugador demo
    conn.execute("""
        INSERT OR IGNORE INTO jugadores 
        (usuario_id, nombre, apellido, telefono, posicion, categoria)
        VALUES (
            (SELECT id FROM usuarios WHERE email='jugador@club.com'),
            'Lucía', 'Gómez', '1122334455', 'Armadora', 'Mayores'
        )
    """)
    
    conn.commit()
    conn.close()
    print("Base de datos inicializada correctamente")

# ====================== RUTAS ======================
@app.route('/')
def index():
    if 'user_id' in session:
        return redirect('/dashboard')
    return render_template('login.html')

@app.route('/login', methods=['POST'])
def login():
    email = request.form['email']
    password = request.form['password']
    
    conn = get_db_connection()
    user = conn.execute('SELECT * FROM usuarios WHERE email = ?', (email,)).fetchone()
    conn.close()
    
    if user and check_password_hash(user['password_hash'], password):
        session['user_id'] = user['id']
        session['tipo'] = user['tipo']
        session['email'] = user['email']
        return redirect('/dashboard')
    else:
        flash('Email o contraseña incorrecta', 'error')
        return redirect('/')

@app.route('/logout')
def logout():
    session.clear()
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
    
    if jugador:
        pago_mes = conn.execute('''
            SELECT * FROM pagos 
            WHERE jugador_id = ? AND mes = ?
        ''', (jugador['id'], mes_actual)).fetchone()
    else:
        pago_mes = None
    
    entrenamientos = conn.execute('''
        SELECT * FROM entrenamientos 
        ORDER BY fecha DESC LIMIT 5
    ''').fetchall()
    
    conn.close()
    
    return render_template('dashboard.html', 
                         jugador=jugador, 
                         pago_mes=pago_mes, 
                         entrenamientos=entrenamientos)

@app.route('/pagos')
def pagos():
    if 'user_id' not in session:
        return redirect('/')
    
    conn = get_db_connection()
    jugador = conn.execute('SELECT id FROM jugadores WHERE usuario_id = ?', (session['user_id'],)).fetchone()
    
    if jugador:
        lista_pagos = conn.execute('''
            SELECT * FROM pagos 
            WHERE jugador_id = ? 
            ORDER BY mes DESC
        ''', (jugador['id'],)).fetchall()
    else:
        lista_pagos = []
    
    conn.close()
    return render_template('pagos.html', pagos=lista_pagos)

@app.route('/confirmar_pago/<mes>', methods=['POST'])
def confirmar_pago(mes):
    if 'user_id' not in session:
        return redirect('/')
    
    conn = get_db_connection()
    jugador = conn.execute('SELECT id FROM jugadores WHERE usuario_id = ?', (session['user_id'],)).fetchone()
    
    if jugador:
        conn.execute('''
            INSERT OR REPLACE INTO pagos 
            (jugador_id, mes, pagado, fecha_confirmacion) 
            VALUES (?, ?, 1, ?)
        ''', (jugador['id'], mes, datetime.now()))
        conn.commit()
        flash('Pago confirmado para el mes ' + mes, 'success')
    
    conn.close()
    return redirect('/pagos')

@app.route('/admin/pagos')
def admin_pagos():
    if session.get('tipo') != 'admin':
        return redirect('/')
    
    conn = get_db_connection()
    pagos_lista = conn.execute('''
        SELECT p.*, j.nombre, j.apellido 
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
    lista = conn.execute('SELECT * FROM entrenamientos ORDER BY fecha DESC').fetchall()
    
    if session['tipo'] == 'admin':
        conn.close()
        return render_template('admin_entrenamientos.html', entrenamientos=lista)
    
    # Para jugadores
    jugador = conn.execute('SELECT id FROM jugadores WHERE usuario_id = ?', (session['user_id'],)).fetchone()
    
    if jugador:
        asistencias_raw = conn.execute('''
            SELECT entrenamiento_id, voy 
            FROM asistencias 
            WHERE jugador_id = ?
        ''', (jugador['id'],)).fetchall()
        asistencias = {a['entrenamiento_id']: a['voy'] for a in asistencias_raw}
    else:
        asistencias = {}
    
    conn.close()
    return render_template('entrenamientos.html', entrenamientos=lista, asistencias=asistencias)

@app.route('/nuevo_entrenamiento', methods=['POST'])
def nuevo_entrenamiento():
    if session.get('tipo') != 'admin':
        return redirect('/')
    
    fecha = request.form['fecha']
    horario = request.form['horario']
    lugar = request.form.get('lugar', 'Cancha Central')
    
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
    jugador = conn.execute('SELECT id FROM jugadores WHERE usuario_id = ?', (session['user_id'],)).fetchone()
    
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

# ====================== INICIO ======================
if __name__ == '__main__':
    init_db()  # Crea la BD la primera vez
    port = int(os.environ.get('PORT', 5000))
    debug_mode = not os.environ.get('RENDER')
    app.run(host='0.0.0.0', port=port, debug=debug_mode)