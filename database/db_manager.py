import sqlite3
from datetime import datetime

class DatabaseManager:
    def __init__(self, db_path):
        self.db_path = db_path

    def get_connection(self):
        return sqlite3.connect(self.db_path)

    # --- MÉTODOS AÑADIDOS/MODIFICADOS PARA MICHELADA ---

    def get_components_for_michelada(self):
        component_names = ('Cerveza Light', 'Cerveza Bacana', 'Cerveza Coronita', 'Cerveza Club', 
                           'Gaseosa Ginger', 'Gaseosa Sprite', 'Gaseosa Cuatro', 'Coca-cola',
                           'Cerveza Poker', 'Cerveza Negra', 'Gaseosa Soda') 
        
        placeholders = ', '.join(['?'] * len(component_names))
        
        query = f'''
            SELECT id, name, stock, sale_price
            FROM products 
            WHERE name IN ({placeholders})
            AND stock > 0
            ORDER BY name
        '''
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(query, component_names)
            return cursor.fetchall()
            
    def deduct_product_stock(self, cursor, product_id, quantity):
        cursor.execute('''
            UPDATE products 
            SET stock = stock - ? 
            WHERE id=? AND stock >= ?
        ''', (quantity, product_id, quantity))
        
        if cursor.rowcount == 0:
             raise ValueError(f"Stock insuficiente para el producto ID: {product_id}.")

    # --- MÉTODOS DE GESTIÓN DE PRODUCTOS Y STOCK ---

    def add_product(self, name, stock, cost_price, sale_price):
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT INTO products (name, stock, cost_price, sale_price)
                VALUES (?, ?, ?, ?)
            ''', (name, stock, cost_price, sale_price))
            return cursor.lastrowid

    def update_product(self, id, name, stock, cost_price, sale_price):
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                UPDATE products 
                SET name=?, stock=?, cost_price=?, sale_price=?
                WHERE id=?
            ''', (name, stock, cost_price, sale_price, id))

    def delete_product(self, id):
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('DELETE FROM products WHERE id=?', (id,))

    def get_all_products(self):
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT * FROM products ORDER BY name')
            return cursor.fetchall()

    def get_product(self, id):
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT * FROM products WHERE id=?', (id,))
            return cursor.fetchone()

    def rename_legacy_products(self):
        with self.get_connection() as conn:
            cursor = conn.cursor()
            try:
                cursor.execute("UPDATE products SET name = ? WHERE name = ?", 
                               ('Ceviche ($23000)', 'Ceviche Combinación ($23000)'))
                
                cursor.execute("UPDATE products SET name = ? WHERE name = ?", 
                               ('Ceviche ($25000)', 'Ceviche Combinación ($25000)'))
                
                cursor.execute("UPDATE products SET name = ? WHERE name = ?", 
                               ('Ceviche ($23000)', 'ceciche combinacion 23000'))

                conn.commit()
            except Exception as e:
                print(f"Error al renombrar productos (ignorable si ya se hizo): {e}")
                conn.rollback()

    # --- MÉTODOS DE VENTA Y RECETAS ---

    def get_recipe_components(self, product_id):
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT r.component_id, r.quantity_needed, p.stock
                FROM recipes r
                JOIN products p ON r.component_id = p.id
                WHERE r.product_id=?
            ''', (product_id,))
            return cursor.fetchall()
            
    def deduct_recipe_stock(self, cursor, product_id, quantity_sold):
        components = self.get_recipe_components(product_id) 
        
        if not components:
            return 

        for component_id, quantity_needed, _ in components: 
            total_to_deduct = quantity_needed * quantity_sold
            
            try:
                self.deduct_product_stock(cursor, component_id, total_to_deduct)
            except ValueError as e:
                raise ValueError(f"Stock insuficiente para componente (ID: {component_id}) de la receta (ID: {product_id}). Error: {e}")

    # --- INICIO DE LA CORRECCIÓN ---
    # 1. Añadir 'virtual_products=None' a la definición de la función
    def record_sale(self, total, payment, change, cart_items, payment_method, table_name=None, virtual_products=None):
        
        # 2. Asegurarse de que virtual_products sea una lista
        if virtual_products is None:
            virtual_products = []
            
        with self.get_connection() as conn:
            cursor = conn.cursor()
            try:
                # 1. Insertar la venta principal
                cursor.execute('''
                    INSERT INTO sales (total_amount, payment_received, change_given, payment_method, table_name)
                    VALUES (?, ?, ?, ?, ?)
                ''', (total, payment, change, payment_method, table_name))
                sale_id = cursor.lastrowid
                
                sale_items_data = []
                
                # 2. Iterar el carrito para descontar stock y preparar 'sale_items'
                for item in cart_items:
                    product_id = item['id']
                    quantity = item['quantity']
                    component_id = item.get('component_id')
                    
                    # --- INICIO DE LA CORRECCIÓN ---
                    # 3. Obtener el nombre del producto
                    product_name = item['name']
                    # --- FIN DE LA CORRECCIÓN ---
                    
                    sale_items_data.append((
                        sale_id,
                        product_id,
                        item['name'], 
                        quantity,
                        item['price'],
                        component_id 
                    ))
                    
                    # --- LÓGICA DE DESCUENTO DE STOCK ---
                    
                    if component_id:
                        # 1. Es una Michelada o similar, descontar el componente
                        self.deduct_product_stock(cursor, component_id, quantity)
                    else:
                        # 2. Revisar si es una receta (Ceviche, Bomba)
                        cursor.execute("SELECT 1 FROM recipes WHERE product_id=?", (product_id,))
                        is_recipe = cursor.fetchone()
                        
                        if is_recipe:
                            # Es una receta, descontar sus ingredientes
                            self.deduct_recipe_stock(cursor, product_id, quantity)
                        else:
                            # --- INICIO DE LA CORRECCIÓN ---
                            # 4. Solo descontar si NO es un producto virtual (como "adicional")
                            if product_name not in virtual_products:
                                self.deduct_product_stock(cursor, product_id, quantity)
                            # --- FIN DE LA CORRECCIÓN ---

                # 3. Insertar los items de la venta
                cursor.executemany('''
                    INSERT INTO sale_items (sale_id, product_id, product_name, quantity, price_per_unit, component_id)
                    VALUES (?, ?, ?, ?, ?, ?)
                ''', sale_items_data)

                conn.commit()
                return sale_id

            except Exception as e:
                conn.rollback()
                raise e 

    def get_sale_details_formatted(self, sale_id):
        with self.get_connection() as conn:
            cursor = conn.cursor()
            
            # Obtener detalles de la venta
            cursor.execute("SELECT date, table_name, total_amount, payment_received, change_given, payment_method FROM sales WHERE id=?", (sale_id,))
            sale_info = cursor.fetchone()
            if not sale_info:
                return f"Factura ID: {sale_id} no encontrada."
                
            date, table, total, payment, change, method = sale_info
            
            # Obtener items
            cursor.execute("SELECT quantity, product_name, price_per_unit FROM sale_items WHERE sale_id=?", (sale_id,))
            items = cursor.fetchall()
            
            # Formatear
            details = f"FACTURA ID: {sale_id}\n"
            details += f"Fecha: {date}\n"
            details += f"Mesa/Venta: {table}\n"
            details += f"Método de Pago: {method}\n"
            details += "----------------------------------\n"
            details += "DETALLES:\n"
            
            total_check = 0
            for qty, name, price in items:
                item_total = qty * price
                total_check += item_total
                details += f" {qty} x {name} ({self.format_price(price)})\n"
                
            details += "----------------------------------\n"
            details += f"TOTAL:    {self.format_price(total)}\n"
            details += f"PAGÓ:     {self.format_price(payment)}\n"
            details += f"CAMBIO:   {self.format_price(change)}\n"
            
            if abs(total - total_check) > 0.01: # Comprobación de consistencia
                 details += f"\nADVERTENCIA: El total registrado ({total}) no coincide con la suma de items ({total_check})."

            return details

    # --- INICIO DE LA NUEVA CORRECCIÓN (ANULAR VENTA) ---
    def cancel_sale_and_restock(self, sale_id):
        with self.get_connection() as conn:
            cursor = conn.cursor()
            
            # 1. Obtener los items de la venta
            cursor.execute("SELECT product_id, quantity, component_id, product_name FROM sale_items WHERE sale_id=?", (sale_id,))
            items_to_restock = cursor.fetchall()
            
            if not items_to_restock:
                raise ValueError("La factura no existe o no tiene items.")

            for product_id, quantity, component_id, product_name in items_to_restock:
                
                # 2. Determinar qué reponer
                if component_id:
                    # Era una Michelada, reponer el componente (cerveza)
                    cursor.execute("UPDATE products SET stock = stock + ? WHERE id=?", (quantity, component_id))
                
                else:
                    # Revisar si era una receta
                    cursor.execute("SELECT 1 FROM recipes WHERE product_id=?", (product_id,))
                    is_recipe = cursor.fetchone()
                    
                    if is_recipe:
                        # Es una receta (Ceviche), reponer sus ingredientes
                        components = self.get_recipe_components(product_id)
                        for comp_id, qty_needed, _ in components:
                            total_to_add = qty_needed * quantity
                            cursor.execute("UPDATE products SET stock = stock + ? WHERE id=?", (total_to_add, comp_id))
                    
                    else:
                        # Es un producto simple.
                        # NO reponer si es un producto virtual puro (como "adicional")
                        # (Asumimos que la lista VIRTUAL_PRODUCTS de main.py incluye "adicional")
                        # Esta es una lógica imperfecta porque db_manager no conoce la lista.
                        # Solo reponemos si el stock NO es 0 (asumiendo que los virtuales puros tienen stock 0).
                        # UNA MEJOR LÓGICA (PERO SIN ACCESO A LA LISTA):
                        # No reponer si el nombre es 'adicional' (hardcoded)
                        
                        if product_name != "adicional": # <-- Lógica simple para no reponer "adicional"
                             cursor.execute("UPDATE products SET stock = stock + ? WHERE id=?", (quantity, product_id))


            # 3. Eliminar la venta (esto borra los sale_items en cascada)
            cursor.execute("DELETE FROM sales WHERE id = ?", (sale_id,))
            conn.commit()
    # --- FIN DE LA NUEVA CORRECCIÓN ---

    def get_sales(self, period='day'):
        with self.get_connection() as conn:
            cursor = conn.cursor()
            
            if period == 'day':
                date_filter = "DATE(date) = DATE('now', 'localtime')"
            elif period == 'week':
                date_filter = "DATE(date) >= DATE('now', 'localtime', '-7 days')"
            elif period == 'month':
                date_filter = "DATE(date) >= DATE('now', 'localtime', '-1 month')"
            elif period == 'year':
                date_filter = "DATE(date) >= DATE('now', 'localtime', '-1 year')"
            else:
                date_filter = "1=1"

            # Se añaden 'payment_method' y 'table_name' a la consulta
            cursor.execute(f'''
                SELECT s.id, s.date, s.total_amount, s.payment_received, s.change_given, s.payment_method, s.table_name, GROUP_CONCAT(
                    si.product_name || ' x' || si.quantity, CHAR(10)
                ) as items
                FROM sales s
                LEFT JOIN sale_items si ON s.id = si.sale_id
                WHERE {date_filter}
                GROUP BY s.id
                ORDER BY s.date DESC
            ''')
            return cursor.fetchall()

    def search_products(self, query):
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM products WHERE name LIKE ? ORDER BY name", ('%' + query + '%',))
            return cursor.fetchall()

    # --- MÉTODOS DE RECETAS (Diálogo) ---
    def get_recipe_components_details(self, recipe_product_id):
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT p.id, p.name, r.quantity_needed
                FROM recipes r
                JOIN products p ON r.component_id = p.id
                WHERE r.product_id = ?
                ORDER BY p.name
            ''', (recipe_product_id,))
            return cursor.fetchall()

    def add_or_update_recipe_component(self, recipe_id, component_id, quantity):
        with self.get_connection() as conn:
            cursor = conn.cursor()
            # Revisar si ya existe
            cursor.execute("SELECT id FROM recipes WHERE product_id=? AND component_id=?", (recipe_id, component_id))
            exists = cursor.fetchone()
            
            if exists:
                cursor.execute("UPDATE recipes SET quantity_needed=? WHERE id=?", (quantity, exists[0]))
            else:
                cursor.execute("INSERT INTO recipes (product_id, component_id, quantity_needed) VALUES (?, ?, ?)",
                               (recipe_id, component_id, quantity))
            conn.commit()

    def delete_recipe_component(self, recipe_id, component_id):
         with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM recipes WHERE product_id=? AND component_id=?", (recipe_id, component_id))
            conn.commit()

    # --- MÉTODOS DE ÓRDENES ABIERTAS (MESAS) ---
    def create_open_order(self, table_name):
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("INSERT INTO open_orders (table_name) VALUES (?)", (table_name,))
            conn.commit()
            
    def delete_open_order(self, order_id):
        with self.get_connection() as conn:
            cursor = conn.cursor()
            # La FK con ON DELETE CASCADE debería borrar los items
            cursor.execute("DELETE FROM open_orders WHERE id=?", (order_id,))
            conn.commit()

    def get_all_open_orders_with_total(self):
         with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT o.id, o.table_name, SUM(oi.quantity * oi.price_per_unit) as total
                FROM open_orders o
                LEFT JOIN open_order_items oi ON o.id = oi.order_id
                GROUP BY o.id, o.table_name
                ORDER BY o.creation_time ASC
            ''')
            return cursor.fetchall()

    def get_items_for_order(self, order_id):
         with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT id, product_name, quantity, price_per_unit, component_id 
                FROM open_order_items
                WHERE order_id=?
            ''', (order_id,))
            return cursor.fetchall()
            
    def get_product_id_for_order_item(self, order_item_id):
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT product_id FROM open_order_items WHERE id=?", (order_item_id,))
            result = cursor.fetchone()
            return result[0] if result else None

    def add_item_to_order_db(self, order_id, product_id, product_name, quantity, price, component_id):
        with self.get_connection() as conn:
            cursor = conn.cursor()
            
            # Revisar si el item (con el mismo component_id) ya existe
            cursor.execute('''
                SELECT id, quantity FROM open_order_items
                WHERE order_id=? AND product_name=? AND 
                      (component_id = ? OR (component_id IS NULL AND ? IS NULL))
            ''', (order_id, product_name, component_id, component_id))
            
            existing = cursor.fetchone()
            
            if existing:
                item_id, current_qty = existing
                new_qty = current_qty + quantity
                cursor.execute("UPDATE open_order_items SET quantity=? WHERE id=?", (new_qty, item_id))
            else:
                cursor.execute('''
                    INSERT INTO open_order_items 
                    (order_id, product_id, product_name, quantity, price_per_unit, component_id)
                    VALUES (?, ?, ?, ?, ?, ?)
                ''', (order_id, product_id, product_name, quantity, price, component_id))
            
            conn.commit()
            
    def remove_item_from_order_db(self, item_id):
        with self.get_connection() as conn:
            cursor = conn.cursor()
            
            # Revisar la cantidad actual
            cursor.execute("SELECT quantity FROM open_order_items WHERE id=?", (item_id,))
            result = cursor.fetchone()
            
            if result:
                current_qty = result[0]
                if current_qty > 1:
                    # Solo reducir cantidad
                    cursor.execute("UPDATE open_order_items SET quantity = quantity - 1 WHERE id=?", (item_id,))
                else:
                    # Eliminar el item
                    cursor.execute("DELETE FROM open_order_items WHERE id=?", (item_id,))
            
            conn.commit()

    # --- FORMATO (Usado en main) ---
    @staticmethod
    def format_price(price):
        if isinstance(price, (int, float)):
            return f"${int(price):,}".replace(",", ".")
        return price