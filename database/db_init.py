import sqlite3
import os

def init_database(db_path):
    
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    # ------------------------------------
    # 1. CREACIÓN DE TABLAS DE INVENTARIO Y VENTA
    # ------------------------------------
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            stock INTEGER NOT NULL,
            cost_price REAL NOT NULL,
            sale_price REAL NOT NULL
        )
    ''')

    cursor.execute('''
        CREATE TABLE IF NOT EXISTS sales (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date TIMESTAMP DEFAULT (datetime('now', 'localtime')),
            total_amount REAL NOT NULL,
            payment_received REAL NOT NULL,
            change_given REAL NOT NULL
        )
    ''')

    cursor.execute('''
        CREATE TABLE IF NOT EXISTS sale_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sale_id INTEGER,
            product_id INTEGER,
            product_name TEXT NOT NULL,
            quantity INTEGER NOT NULL,
            price_per_unit REAL NOT NULL,
            FOREIGN KEY (sale_id) REFERENCES sales(id) ON DELETE CASCADE,
            FOREIGN KEY (product_id) REFERENCES products(id)
        )
    ''')
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS recipes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_id INTEGER NOT NULL,
            component_id INTEGER NOT NULL,
            quantity_needed INTEGER NOT NULL,
            FOREIGN KEY (product_id) REFERENCES products(id) ON DELETE CASCADE,
            FOREIGN KEY (component_id) REFERENCES products(id) ON DELETE CASCADE
        )
    ''')
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS open_orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            table_name TEXT UNIQUE NOT NULL,
            creation_time TIMESTAMP DEFAULT (datetime('now', 'localtime'))
        )
    ''')

    cursor.execute('''
        CREATE TABLE IF NOT EXISTS open_order_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id INTEGER NOT NULL,
            product_id INTEGER NOT NULL,
            product_name TEXT NOT NULL,
            quantity INTEGER NOT NULL,
            price_per_unit REAL NOT NULL,
            component_id INTEGER NULL, -- Usado para Micheladas
            FOREIGN KEY (order_id) REFERENCES open_orders(id) ON DELETE CASCADE,
            FOREIGN KEY (product_id) REFERENCES products(id),
            FOREIGN KEY (component_id) REFERENCES products(id)
        )
    ''')

    # --- INICIO DE LAS CORRECCIONES DE BD ---
    
    # 2. Arreglar la tabla 'sale_items' (de la vez anterior)
    try:
        cursor.execute("ALTER TABLE sale_items ADD COLUMN component_id INTEGER NULL REFERENCES products(id)")
        print("Columna 'component_id' añadida a 'sale_items'.")
    except sqlite3.OperationalError as e:
        if "duplicate column name" in str(e):
            pass 
        else:
            raise e 
            
    # --- INICIO DE LA NUEVA CORRECCIÓN (MÉTODO PAGO Y MESA) ---
    
    # 3. Arreglar la tabla 'sales' para método de pago
    try:
        cursor.execute("ALTER TABLE sales ADD COLUMN payment_method TEXT DEFAULT 'Efectivo'")
        print("Columna 'payment_method' añadida a 'sales'.")
    except sqlite3.OperationalError as e:
        if "duplicate column name" in str(e):
            pass 
        else:
            raise e

    # 4. Arreglar la tabla 'sales' para nombre de mesa
    try:
        cursor.execute("ALTER TABLE sales ADD COLUMN table_name TEXT NULL")
        print("Columna 'table_name' añadida a 'sales'.")
    except sqlite3.OperationalError as e:
        if "duplicate column name" in str(e):
            pass 
        else:
            raise e
            
    # --- FIN DE LAS NUEVAS CORRECCIONES ---

    # ------------------------------------
    # 3. INSERCIÓN DE PRODUCTOS INICIALES
    # ------------------------------------
    cursor.execute("SELECT COUNT(id) FROM products")
    product_count = cursor.fetchone()[0]

    if product_count == 0:
        print("Base de datos nueva detectada. Insertando productos iniciales...")
        initial_products = [
            # ID | NAME | STOCK | COST | PRICE
            (1, "Michelada", 0, 5000.0, 15000.0), # Producto Virtual Dinámico (Stock 0)
            (None, "Michelada Tradicional", 0, 5000.0, 15000.0), # Producto Virtual Dinámico (Stock 0)
            
            # Cervezas
            (None, "Cerveza Light", 20, 4000.0, 7000.0),
            (None, "Cerveza Bacana", 20, 3500.0, 6500.0),
            (None, "Cerveza Coronita", 15, 5000.0, 9000.0),
            (None, "Cerveza Club", 25, 3800.0, 6800.0),
            (None, "Cerveza Poker", 20, 3000.0, 6000.0),
            (None, "Cerveza Negra", 20, 4000.0, 7000.0),

            # Gaseosas
            (None, "Gaseosa Ginger", 15, 2500.0, 4000.0),
            (None, "Gaseosa Sprite", 15, 2500.0, 4000.0),
            (None, "Gaseosa Cuatro", 15, 2500.0, 4000.0),
            (None, "Coca-cola", 15, 2500.0, 4000.0),
            (None, "Gaseosa Soda", 15, 2500.0, 4000.0),

            # Productos de Receta (Ingredientes)
            (None, "Ceviche Individual", 20, 8000.0, 13000.0), # Ingrediente
            (None, "Ceviche Mediano", 10, 12000.0, 17000.0),  # Ingrediente
            
            # Productos de Receta (Virtuales)
            (None, "Ceviche ($23000)", 0, 16000.0, 23000.0), # Virtual (Receta)
            (None, "Ceviche ($25000)", 0, 20000.0, 25000.0), # Virtual (Receta)
            (None, "Bomba de 23000", 0, 8000.0, 23000.0),   # Virtual (Receta)
            (None, "Bomba de 25000", 0, 12000.0, 25000.0),  # Virtual (Receta)
            
            # Otros
            (None, "Agua", 20, 1500.0, 3000.0),
            
            # Producto Virtual Puro (para la corrección)
            (None, "adicional", 0, 0.0, 1.0) # Stock 0, Virtual Puro
        ]
        
        cursor.executemany('''
            INSERT INTO products (id, name, stock, cost_price, sale_price) 
            VALUES (?, ?, ?, ?, ?)
        ''', initial_products)
        
        print(f"{len(initial_products)} productos insertados.")

    # ------------------------------------
    # 4. INSERCIÓN DE RECETAS INICIALES
    # ------------------------------------
    cursor.execute("SELECT COUNT(id) FROM recipes")
    recipe_count = cursor.fetchone()[0]
    
    if recipe_count == 0 and product_count == 0: # Solo si la BD es totalmente nueva
        print("Insertando recetas iniciales...")
        
        def get_id(name):
            cursor.execute("SELECT id FROM products WHERE name=?", (name,))
            result = cursor.fetchone()
            return result[0] if result else None

        id_individual = get_id("Ceviche Individual")
        id_mediano = get_id("Ceviche Mediano")
        id_comb_23000 = get_id("Ceviche ($23000)")
        id_comb_25000 = get_id("Ceviche ($25000)")
        id_bomba_23000 = get_id("Bomba de 23000")
        id_bomba_25000 = get_id("Bomba de 25000")

        recipes_data = []
        
        if id_comb_23000 and id_individual:
            recipes_data.append((id_comb_23000, id_individual, 2))
        
        if id_comb_25000 and id_individual and id_mediano:
            recipes_data.append((id_comb_25000, id_individual, 1))
            recipes_data.append((id_comb_25000, id_mediano, 1))
            
        if id_bomba_23000 and id_individual: 
            recipes_data.append((id_bomba_23000, id_individual, 1)) 

        if id_bomba_25000 and id_mediano:
            recipes_data.append((id_bomba_25000, id_mediano, 1))

        if recipes_data:
            cursor.executemany('''
                INSERT INTO recipes (product_id, component_id, quantity_needed)
                VALUES (?, ?, ?)
            ''', recipes_data)
            print(f"{len(recipes_data)} componentes de recetas insertados.")
            

    # Guardar cambios
    conn.commit()
    conn.close()

if __name__ == '__main__':
    # Para pruebas, crea la BD en el directorio actual
    print("Inicializando base de datos de prueba (test.db)...")
    db_file = 'test.db'
    if os.path.exists(db_file):
        os.remove(db_file)
        print("Base de datos anterior eliminada.")
        
    init_database(db_file)
    print("Base de datos de prueba 'test.db' creada e inicializada.")