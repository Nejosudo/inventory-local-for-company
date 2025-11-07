import sqlite3
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
from database.db_manager import DatabaseManager
from database.db_init import init_database
import os
import sys

# --- Configuración de la ruta de la Base de Datos ---
app_name = "InventarioMarvin"

if sys.platform == "win32":
    app_data_path = os.path.join(os.environ['APPDATA'], app_name)
else:
    app_data_path = os.path.join(os.path.expanduser('~'), '.config', app_name)

os.makedirs(app_data_path, exist_ok=True)
db_path = os.path.join(app_data_path, 'inventory.db')
# --- Fin de la configuración de ruta ---


class InventorySystem:
    @staticmethod
    def format_price(price):
        if isinstance(price, (int, float)):
            return f"${int(price):,}".replace(",", ".")
        return price

    @staticmethod
    def unformat_price(price_str):
        if isinstance(price_str, str):
            return float(price_str.replace('$', '').replace('.', '').replace(',', ''))
        return float(price_str)
    
    def __init__(self, root):
        self.root = root
        self.root.title("Sistema de Inventario")
        self.root.state('zoomed') 
        
        init_database(db_path)
        
        self.db = DatabaseManager(db_path)
        
        self.db.rename_legacy_products()
        
        # --- Listas de Productos Especiales ---
        self.DYNAMIC_VIRTUAL_PRODUCTS = ["Michelada", "Michelada Tradicional"] 
        
        # --- INICIO DE LA NUEVA CORRECCIÓN ("adicional") ---
        static_virtual_products = [
            "Ceviche ($23000)",
            "Ceviche ($25000)",
            "Bomba de 23000",
            "Bomba de 25000",
            "adicional"  # <-- ESTA LÍNEA ES LA CORRECCIÓN. YA ESTÁ AQUÍ.
        ]
        # --- FIN DE LA NUEVA CORRECCIÓN ---
        
        self.VIRTUAL_PRODUCTS = static_virtual_products + self.DYNAMIC_VIRTUAL_PRODUCTS
        self.MICHELADA_FLAVORS = ["Mango", "Maracumango", "Frutos Rojos", "Cerezada"]
        
        self.MICHELADA_SURCHARGES = {
            "Cerveza Coronita": 1000,
            "Cerveza Club": 1000
        }
        
        self.current_order_id = None
        self.current_order_total = 0.0
        
        # --- Configuración de la Interfaz (Tabs) ---
        self.notebook = ttk.Notebook(root)
        self.notebook.pack(expand=True, fill='both', padx=5, pady=5)
        
        self.quick_sale_tab = ttk.Frame(self.notebook)
        self.tables_tab = ttk.Frame(self.notebook) 
        self.invoices_tab = ttk.Frame(self.notebook)
        self.inventory_tab = ttk.Frame(self.notebook) 
        
        self.notebook.add(self.quick_sale_tab, text='Venta Rápida')
        self.notebook.add(self.tables_tab, text='Mesas') 
        self.notebook.add(self.invoices_tab, text='Facturas')
        self.notebook.add(self.inventory_tab, text='Inventario')

        style = ttk.Style(self.root)
        style.theme_use('clam')
        style.configure('Venta.TButton', font=('Arial', 14, 'bold'))
        style.configure('Gestion.TButton', font=('Arial', 10))
        style.configure('Peligro.TButton', font=('Arial', 10), background="#EC1C1C", foreground='black')
        style.map('Peligro.TButton',
            foreground=[('active', 'black')],
            background=[('active', "#F55454")]
        )

        style.configure('Treeview', rowheight=25,font=('Arial', 12))
        style.configure('Treeview.Heading', font=('Arial', 10, 'bold'))
        style.configure("Treeview.Cell", padding=(5, 2))
        
        self.setup_quick_sale_tab() 
        self.setup_tables_tab() 
        self.setup_invoices_tab()
        self.setup_inventory_tab()
        
        self.notebook.bind('<<NotebookTabChanged>>', self.on_tab_change)
        
        self.load_product_list()

    def on_tab_change(self, event):
        selected_tab = self.notebook.tab(self.notebook.select(), "text")
        
        try:
            if selected_tab == 'Mesas':
                self.load_open_orders()
                self.load_product_list_tables()
            elif selected_tab == 'Venta Rápida':
                self.load_product_list()
            elif selected_tab == 'Inventario':
                self.load_products()
            elif selected_tab == 'Facturas':
                self.load_invoices()
        except Exception as e:
            messagebox.showerror("Error al cambiar de pestaña", f"No se pudieron cargar los datos: {e}")
            
    # --- MÉTODOS DE MICHELADA (Diálogo) ---

    # Se usa product_base_name para saber si es "Michelada Tradicional"
    def get_michelada_component_dialog(self, base_product_price, product_base_name):
        
        try:
            components = self.db.get_components_for_michelada()
        except Exception as e:
            messagebox.showerror("Error de Base de Datos", f"No se pudieron obtener los componentes: {e}")
            return None, None, None
            
        if not components:
            messagebox.showerror("Error de Stock", "No hay cervezas o gaseosas con stock positivo para preparar micheladas.")
            return None, None, None

        dialog = tk.Toplevel(self.root)
        dialog.title("Seleccionar Michelada")
        dialog.transient(self.root) 
        dialog.grab_set() 
        dialog_result = None 

        # Modificación: Si es "Michelada Tradicional", el sabor por defecto es "Tradicional" y no seleccionable
        is_traditional = (product_base_name == "Michelada Tradicional")
        default_flavor = "Tradicional" if is_traditional else self.MICHELADA_FLAVORS[0]
        
        selected_flavor = tk.StringVar(value=default_flavor)
        selected_component_id = tk.IntVar(value=0)
        
        component_data = {}
        
        main_frame = ttk.Frame(dialog, padding="10")
        main_frame.pack()

        # Modificación para eliminar la opción 1 de sabor para "Michelada Tradicional"
        base_label_text = "2. Seleccione la BASE (Cerveza/Gaseosa):"
        
        if not is_traditional:
            ttk.Label(main_frame, text="1. Seleccione el SABOR:", font=('Arial', 10, 'bold')).pack(fill='x', pady=(0, 5))
            flavor_frame = ttk.Frame(main_frame)
            flavor_frame.pack(fill='x', pady=5)
            
            for flavor in self.MICHELADA_FLAVORS:
                 ttk.Radiobutton(flavor_frame, text=flavor, variable=selected_flavor, value=flavor).pack(side='left', padx=5)
        else:
            # Si es tradicional, la base se convierte en la opción 1
            base_label_text = "1. Seleccione la BASE (Cerveza/Gaseosa):"

        ttk.Label(main_frame, text=base_label_text, font=('Arial', 10, 'bold')).pack(fill='x', pady=(10, 5))
        
        component_frame = ttk.Frame(main_frame)
        component_frame.pack(fill='x', pady=5)
        
        for comp_id, comp_name, stock, comp_sale_price in components:
            
            surcharge = self.MICHELADA_SURCHARGES.get(comp_name, 0)
            final_price = base_product_price + surcharge
            
            component_data[comp_id] = (comp_name, final_price)
            
            rb_text = f"{comp_name} (Stock: {stock}) - {self.format_price(final_price)}"
            
            rb = ttk.Radiobutton(component_frame, 
                                 text=rb_text, 
                                 variable=selected_component_id, 
                                 value=comp_id,
                                 state=tk.NORMAL if stock > 0 else tk.DISABLED)
            rb.pack(fill='x', padx=5, pady=2)
            
        def confirm_selection():
            nonlocal dialog_result
            comp_id = selected_component_id.get()
            flavor = selected_flavor.get()
            
            if comp_id == 0:
                messagebox.showwarning("Advertencia", "Debe seleccionar la base de bebida.", parent=dialog)
                return

            comp_name, final_price = component_data.get(comp_id, ("Desconocido", base_product_price))
            
            dialog_result = (comp_id, comp_name, flavor, final_price)
            dialog.destroy()
            
        ttk.Button(main_frame, text="Confirmar Michelada", command=confirm_selection, style="Venta.TButton").pack(fill='x', pady=10)

        dialog.update_idletasks()
        width = dialog.winfo_width()
        height = dialog.winfo_height()
        x = (self.root.winfo_x() + (self.root.winfo_width() // 2)) - (width // 2)
        y = (self.root.winfo_y() + (self.root.winfo_height() // 2)) - (height // 2)
        dialog.geometry(f'{width}x{height}+{x}+{y}')

        dialog.wait_window()

        if dialog_result:
            comp_id, comp_name, flavor, final_price = dialog_result
            
            # Se usa el argumento 'product_base_name' que se pasa a esta función
            
            # Se construye el nombre de forma condicional para "Michelada Tradicional"
            if is_traditional:
                 full_name = f"{product_base_name} c/ {comp_name}"
            else:
                 full_name = f"{product_base_name} ({flavor}) c/ {comp_name}"
                 
            return comp_id, full_name, final_price
        
        return None, None, None
    
    # --- PESTAÑA: VENTA RÁPIDA ---

    def setup_quick_sale_tab(self):
        paned = ttk.PanedWindow(self.quick_sale_tab, orient=tk.HORIZONTAL)
        paned.pack(fill='both', expand=True, padx=5, pady=5)
        
        left_frame = ttk.Frame(paned)
        paned.add(left_frame, weight=1)
        
        search_frame = ttk.LabelFrame(left_frame, text="Buscar Producto")
        search_frame.pack(fill='x', padx=5, pady=5)
        
        self.search_var_qs = tk.StringVar()
        self.search_var_qs.trace('w', lambda *args: self.update_product_list(self.search_var_qs.get(), self.products_list))
        ttk.Entry(search_frame, textvariable=self.search_var_qs, font=('Arial', 20, 'bold')).pack(padx=5, pady=5, fill='x')
        
        products_frame = ttk.LabelFrame(left_frame, text="Productos Disponibles")
        products_frame.pack(fill='both', expand=True, padx=5, pady=5)
        
        self.products_list = ttk.Treeview(products_frame, columns=('name', 'stock', 'price'), show='headings')
        self.products_list.heading('name', text='Producto')
        self.products_list.heading('stock', text='Stock')
        self.products_list.heading('price', text='Precio')
        self.products_list.column('name', width=250)
        self.products_list.column('stock', width=80, anchor='center')
        self.products_list.column('price', width=100, anchor='e')
        self.products_list.pack(fill='both', expand=True, padx=5, pady=5)
        self.products_list.bind('<Double-1>', self.add_to_cart)
        
        right_frame = ttk.Frame(paned)
        paned.add(right_frame, weight=1)
        
        cart_frame = ttk.LabelFrame(right_frame, text="Carrito")
        cart_frame.pack(fill='both', expand=True, padx=5, pady=5)
        
        self.cart_tree = ttk.Treeview(cart_frame, columns=('name', 'quantity', 'price', 'total', 'product_id', 'component_id'), show='headings')
        
        self.cart_tree.heading('name', text='Producto')
        self.cart_tree.heading('quantity', text='Cantidad')
        self.cart_tree.heading('price', text='Precio Venta')
        self.cart_tree.heading('total', text='Total')
        
        self.cart_tree.heading('product_id', text='ID')
        self.cart_tree.heading('component_id', text='Comp. ID')
        self.cart_tree.column('product_id', width=0, stretch=tk.NO)
        self.cart_tree.column('component_id', width=0, stretch=tk.NO)
        
        self.cart_tree.column('name', width=250)
        self.cart_tree.column('quantity', width=80, anchor='center')
        self.cart_tree.column('price', width=100, anchor='e')
        self.cart_tree.column('total', width=100, anchor='e')
        self.cart_tree.pack(fill='both', expand=True, padx=5, pady=5)
        
        ttk.Button(right_frame, text="Eliminar Producto del Carrito", command=self.remove_from_cart, style="Gestion.TButton").pack(fill='x', padx=5, pady=(0, 5))
        
        payment_frame = ttk.Frame(self.quick_sale_tab)
        payment_frame.pack(fill='x', padx=5, pady=5)

        ttk.Button(payment_frame, text="Procesar Venta", command=self.process_sale, style="Venta.TButton").pack(side='right', padx=5, ipady=10)
        
        self.payment_var_qs = tk.StringVar()
        payment_entry = ttk.Entry(payment_frame, textvariable=self.payment_var_qs, font=('Arial', 14, 'bold'), width=12, justify='right')
        payment_entry.pack(side='right', padx=5, ipady=5)
        payment_entry.bind("<Return>", lambda event: self.process_sale())
        ttk.Label(payment_frame, text="Pago:", font=('Arial', 14, 'bold')).pack(side='right', padx=5)
        
        self.total_var_qs = tk.StringVar(value=self.format_price(0))
        ttk.Label(payment_frame, textvariable=self.total_var_qs, font=('Arial', 20, 'bold'), relief="sunken", anchor="e", padding=(5,5)).pack(side='right', padx=5)
        ttk.Label(payment_frame, text="Total:", font=('Arial', 20, 'bold')).pack(side='right', padx=5)
        
        payment_method_frame = ttk.Frame(payment_frame)
        payment_method_frame.pack(side='right', padx=10)
        
        self.payment_method_qs = tk.StringVar(value="Efectivo")
        ttk.Label(payment_method_frame, text="Método de Pago:", font=('Arial', 10, 'bold')).pack(anchor='w')
        ttk.Radiobutton(payment_method_frame, text="Efectivo", variable=self.payment_method_qs, value="Efectivo").pack(anchor='w', fill='x')
        ttk.Radiobutton(payment_method_frame, text="Transferencia", variable=self.payment_method_qs, value="Transferencia").pack(anchor='w', fill='x')


    def load_product_list(self):
        self.update_product_list(self.search_var_qs.get(), self.products_list)

    def update_product_list(self, query, treeview):
        for item in treeview.get_children():
            treeview.delete(item)
        
        try:
            products = self.db.search_products(query) if query else self.db.get_all_products()
            for product in products:
                is_virtual = product[1] in self.VIRTUAL_PRODUCTS
                stock = product[2]
                if stock > 0 or is_virtual:
                    stock_display = "N/A" if is_virtual else stock
                    
                    treeview.insert('', 'end', iid=product[0], 
                                        tags=(product[0],), 
                                        values=(product[1], stock_display, self.format_price(product[4])))
        except Exception as e:
            messagebox.showerror("Error de Carga", f"No se pudieron cargar los productos: {e}")

    def add_to_cart(self, event=None):
        try:
            active_list = None
            if self.notebook.tab(self.notebook.select(), "text") == 'Venta Rápida':
                active_list = self.products_list
            elif self.notebook.tab(self.notebook.select(), "text") == 'Mesas':
                active_list = self.products_list_tables
            else:
                return 

            if not active_list.selection():
                return 
                
            selected_iid = active_list.selection()[0]
            product = active_list.item(selected_iid)
            
            product_id = int(product['tags'][0]) 
            product_values = product['values']
            
            product_name = product_values[0]
            stock_str = product_values[1]
            stock = int(stock_str) if stock_str != 'N/A' else 999
            sale_price = self.unformat_price(product_values[2])
            
            component_id = None
            component_name = ""

            # --- MODIFICACIÓN: "adicional" y otros virtuales puros SÍ TIENEN stock 0 ---
            # Solo fallar si NO es virtual Y el stock es 0
            # La lógica de Ceviche (VIRTUAL_PRODUCTS) funciona aquí
            if product_name not in self.VIRTUAL_PRODUCTS and stock <= 0:
                messagebox.showwarning("Sin Stock", f"El producto '{product_name}' está agotado.")
                return

            if product_name in self.DYNAMIC_VIRTUAL_PRODUCTS:
                # Se pasa el nombre del producto al diálogo para la lógica condicional
                comp_id, full_name, final_price = self.get_michelada_component_dialog(sale_price, product_name)
                
                if not comp_id: 
                    return
                
                component_id = comp_id
                product_name = full_name
                sale_price = final_price

            active_cart = None
            update_total_func = None
            if self.notebook.tab(self.notebook.select(), "text") == 'Venta Rápida':
                active_cart = self.cart_tree
                update_total_func = self.update_total_qs
            elif self.notebook.tab(self.notebook.select(), "text") == 'Mesas':
                if not self.current_order_id:
                    messagebox.showwarning("Sin Orden", "Seleccione una mesa o cree una nueva antes de añadir productos.")
                    return
                self.db.add_item_to_order_db(self.current_order_id, product_id, product_name, 1, sale_price, component_id)
                self.load_order_items(self.current_order_id)
                self.load_open_orders()
                return 

            if not active_cart or not update_total_func:
                return 

            existing_item_iid = None
            for iid in active_cart.get_children():
                item_values = active_cart.item(iid, 'values')
                if item_values[0] == product_name and str(item_values[5]) == str(component_id if component_id else ''):
                    existing_item_iid = iid
                    break
            
            if existing_item_iid:
                current_qty = int(active_cart.item(existing_item_iid, 'values')[1])
                new_qty = current_qty + 1
                new_total = new_qty * sale_price
                
                active_cart.item(existing_item_iid, values=(
                    product_name, 
                    new_qty, 
                    self.format_price(sale_price), 
                    self.format_price(new_total),
                    product_id,
                    component_id if component_id else ''
                ))
            else:
                total = 1 * sale_price
                active_cart.insert('', 'end', values=(
                    product_name, 
                    1, 
                    self.format_price(sale_price), 
                    self.format_price(total),
                    product_id,
                    component_id if component_id else ''
                ))

            update_total_func()

        except IndexError:
            pass 
        except Exception as e:
            messagebox.showerror("Error al añadir", f"Ocurrió un error: {e}")
            import traceback
            traceback.print_exc()
            
    def remove_from_cart(self):
        try:
            selected_item_iid = self.cart_tree.selection()[0]
            
            values = self.cart_tree.item(selected_item_iid, 'values')
            current_qty = int(values[1])
            
            if current_qty > 1:
                new_qty = current_qty - 1
                sale_price = self.unformat_price(values[2]) 
                new_total = new_qty * sale_price
                
                product_id = values[4]
                component_id = values[5]
                
                self.cart_tree.item(selected_item_iid, values=(
                    values[0], 
                    new_qty, 
                    values[2], 
                    self.format_price(new_total),
                    product_id,
                    component_id
                ))
            else:
                self.cart_tree.delete(selected_item_iid)
            
            self.update_total_qs()
            
        except IndexError:
            messagebox.showwarning("Advertencia", "Seleccione un producto del carrito para eliminar.")
        except Exception as e:
            messagebox.showerror("Error", f"No se pudo actualizar el carrito: {e}")

    def update_total_qs(self):
        total = 0
        for item in self.cart_tree.get_children():
            total += self.unformat_price(self.cart_tree.item(item)['values'][3])
        self.total_var_qs.set(self.format_price(total))
        return total

    def process_sale(self):
        cart_items = []
        for iid in self.cart_tree.get_children():
            values = self.cart_tree.item(iid, 'values')
            cart_items.append({
                'name': values[0],
                'quantity': int(values[1]),
                'price': self.unformat_price(values[2]),
                'id': int(values[4]), 
                'component_id': int(values[5]) if values[5] else None 
            })

        if not cart_items:
            messagebox.showwarning("Carrito Vacío", "No hay productos en el carrito para procesar.")
            return

        try:
            total = self.unformat_price(self.total_var_qs.get())
            payment_str = self.payment_var_qs.get().replace('.', '').replace(',', '')
            
            if not payment_str:
                messagebox.showwarning("Pago Faltante", "Debe ingresar el monto del pago.")
                return

            payment = float(payment_str)
            
            if payment < total:
                messagebox.showwarning("Pago Insuficiente", f"El pago ({self.format_price(payment)}) es menor que el total ({self.format_price(total)}).")
                return
                
            change = payment - total

        except ValueError:
            messagebox.showerror("Error de Formato", "El monto del pago no es válido.")
            return
            
        payment_method = self.payment_method_qs.get()
        table_name = "Venta Rápida" 
        
        confirm = messagebox.askyesno("Confirmar Venta",
                                      f"Total: {self.format_price(total)}\n"
                                      f"Pago: {self.format_price(payment)} ({payment_method})\n"
                                      f"Cambio: {self.format_price(change)}\n\n"
                                      "¿Desea registrar esta venta?")
        if not confirm:
            return

        try:
            # --- INICIO DE LA CORRECCIÓN ---
            # Se pasa self.VIRTUAL_PRODUCTS a la función de la base de datos
            sale_id = self.db.record_sale(total, payment, change, cart_items, payment_method, table_name, self.VIRTUAL_PRODUCTS)
            # --- FIN DE LA CORRECCIÓN ---
            
            messagebox.showinfo("Venta Exitosa", f"Venta registrada con éxito.\nCambio: {self.format_price(change)}")
            
            self.cart_tree.delete(*self.cart_tree.get_children())
            self.payment_var_qs.set("")
            self.payment_method_qs.set("Efectivo")
            self.update_total_qs()
            
            self.load_product_list()
            if hasattr(self, 'products_list_tables'):
                 self.load_product_list_tables()
            self.load_products() 
            
            # --- INICIO DE LA MODIFICACIÓN (NO SALTAR A FACTURAS) ---
            # self.show_invoice_details(sale_id)
            # self.load_invoices()
            # --- FIN DE LA MODIFICACIÓN ---

        except ValueError as ve:
            messagebox.showerror("Error de Stock", f"No se pudo registrar la venta:\n{ve}")
        except Exception as e:
            messagebox.showerror("Error de Base de Datos", f"No se pudo registrar la venta:\n{e}")
            import traceback
            traceback.print_exc()

    # --- LÓGICA DE MESAS (ÓRDENES ABIERTAS) ---
    
    def setup_tables_tab(self):
        paned = ttk.PanedWindow(self.tables_tab, orient=tk.HORIZONTAL)
        paned.pack(fill='both', expand=True, padx=5, pady=5)

        # Izquierda: Lista de Productos
        left_frame = ttk.Frame(paned)
        paned.add(left_frame, weight=1)

        search_frame_tables = ttk.LabelFrame(left_frame, text="Buscar Producto")
        search_frame_tables.pack(fill='x', padx=5, pady=5)
        
        self.search_var_tables = tk.StringVar()
        self.search_var_tables.trace('w', lambda *args: self.update_product_list(self.search_var_tables.get(), self.products_list_tables))
        ttk.Entry(search_frame_tables, textvariable=self.search_var_tables, font=('Arial', 20, 'bold')).pack(padx=5, pady=5, fill='x')

        products_frame = ttk.LabelFrame(left_frame, text="Productos Disponibles")
        products_frame.pack(fill='both', expand=True, padx=5, pady=5)
        
        self.products_list_tables = ttk.Treeview(products_frame, columns=('name', 'stock', 'price'), show='headings')
        self.products_list_tables.heading('name', text='Producto')
        self.products_list_tables.heading('stock', text='Stock')
        self.products_list_tables.heading('price', text='Precio')
        self.products_list_tables.column('name', width=250)
        self.products_list_tables.column('stock', width=80, anchor='center')
        self.products_list_tables.column('price', width=100, anchor='e')
        self.products_list_tables.pack(fill='both', expand=True, padx=5, pady=5)
        self.products_list_tables.bind('<Double-1>', self.add_to_cart)

        # Centro: Órdenes Abiertas (Mesas)
        center_frame = ttk.Frame(paned)
        paned.add(center_frame, weight=1)

        tables_frame = ttk.LabelFrame(center_frame, text="Órdenes Abiertas")
        tables_frame.pack(fill='both', expand=True, padx=5, pady=5)
        
        self.orders_list = ttk.Treeview(tables_frame, columns=('table_name', 'total'), show='headings')
        self.orders_list.heading('table_name', text='Mesa/Nombre')
        self.orders_list.heading('total', text='Total')
        self.orders_list.column('table_name', width=150)
        self.orders_list.column('total', width=100, anchor='e')
        self.orders_list.pack(fill='both', expand=True, padx=5, pady=5)
        self.orders_list.bind('<<TreeviewSelect>>', self.on_order_select)
        
        table_button_frame = ttk.Frame(center_frame)
        table_button_frame.pack(fill='x', padx=5, pady=(0, 5))
        
        ttk.Button(table_button_frame, text="Nueva Mesa", command=self.create_new_order, style="Gestion.TButton").pack(side='left', expand=True, fill='x', padx=(0,2))
        ttk.Button(table_button_frame, text="Eliminar Mesa", command=self.delete_selected_order, style="Peligro.TButton").pack(side='left', expand=True, fill='x', padx=(2,0))


        # Derecha: Items de la Orden (Cuenta Individual)
        right_frame = ttk.Frame(paned)
        paned.add(right_frame, weight=1)
        
        order_items_frame = ttk.LabelFrame(right_frame, text="Cuenta Individual (Mesa: ---)")
        order_items_frame.pack(fill='both', expand=True, padx=5, pady=5)
        self.order_items_frame_label = order_items_frame 
        
        self.order_items_tree = ttk.Treeview(order_items_frame, columns=('name', 'quantity', 'price', 'total'), show='headings')
        self.order_items_tree.heading('name', text='Producto')
        self.order_items_tree.heading('quantity', text='Cantidad')
        self.order_items_tree.heading('price', text='Precio Venta')
        self.order_items_tree.heading('total', text='Total')
        self.order_items_tree.column('name', width=200)
        self.order_items_tree.column('quantity', width=60, anchor='center')
        self.order_items_tree.column('price', width=80, anchor='e')
        self.order_items_tree.column('total', width=80, anchor='e')
        self.order_items_tree.pack(fill='both', expand=True, padx=5, pady=5)

        ttk.Button(right_frame, text="Eliminar Producto de la Cuenta", command=self.remove_from_order, style="Gestion.TButton").pack(fill='x', padx=5, pady=(0, 5))
        
        # Frame de Pago (para Mesas)
        payment_frame_tables = ttk.Frame(self.tables_tab)
        payment_frame_tables.pack(fill='x', padx=5, pady=5)

        ttk.Button(payment_frame_tables, text="Cerrar y Pagar Mesa", command=self.close_order, style="Venta.TButton").pack(side='right', padx=5, ipady=10)
        
        self.payment_var_tables = tk.StringVar()
        payment_entry_tables = ttk.Entry(payment_frame_tables, textvariable=self.payment_var_tables, font=('Arial', 14, 'bold'), width=12, justify='right')
        payment_entry_tables.pack(side='right', padx=5, ipady=5)
        payment_entry_tables.bind("<Return>", lambda event: self.close_order())
        ttk.Label(payment_frame_tables, text="Pago:", font=('Arial', 14, 'bold')).pack(side='right', padx=5)

        self.total_var_tables = tk.StringVar(value=self.format_price(0))
        ttk.Label(payment_frame_tables, textvariable=self.total_var_tables, font=('Arial', 20, 'bold'), relief="sunken", anchor="e", padding=(5,5)).pack(side='right', padx=5)
        ttk.Label(payment_frame_tables, text="Total (Mesa):", font=('Arial', 20, 'bold')).pack(side='right', padx=5)
        
        payment_method_frame_tables = ttk.Frame(payment_frame_tables)
        payment_method_frame_tables.pack(side='right', padx=10)
        
        self.payment_method_tables = tk.StringVar(value="Efectivo")
        ttk.Label(payment_method_frame_tables, text="Método de Pago:", font=('Arial', 10, 'bold')).pack(anchor='w')
        ttk.Radiobutton(payment_method_frame_tables, text="Efectivo", variable=self.payment_method_tables, value="Efectivo").pack(anchor='w', fill='x')
        ttk.Radiobutton(payment_method_frame_tables, text="Transferencia", variable=self.payment_method_tables, value="Transferencia").pack(anchor='w', fill='x')

    def load_product_list_tables(self):
        self.update_product_list(self.search_var_tables.get(), self.products_list_tables)

    def load_open_orders(self):
        selected_order_id = self.current_order_id

        for item in self.orders_list.get_children():
            self.orders_list.delete(item)
            
        try:
            orders = self.db.get_all_open_orders_with_total()
            for order in orders:
                order_id, table_name, total = order
                total_display = self.format_price(total if total else 0)
                self.orders_list.insert('', 'end', iid=order_id, tags=(order_id,), values=(table_name, total_display))
            
            if selected_order_id and self.orders_list.exists(selected_order_id):
                self.orders_list.selection_set(selected_order_id)
                self.orders_list.focus(selected_order_id)

        except Exception as e:
            messagebox.showerror("Error de Carga", f"No se pudieron cargar las órdenes abiertas: {e}")
            
    def on_order_select(self, event):
        try:
            if not self.orders_list.selection():
                self.current_order_id = None
                self.current_order_total = 0.0
                self.total_var_tables.set(self.format_price(0))
                self.order_items_frame_label.config(text="Cuenta Individual (Mesa: ---)")
                for item in self.order_items_tree.get_children():
                    self.order_items_tree.delete(item)
                return
                
            selected_iid = self.orders_list.selection()[0]
            self.current_order_id = int(self.orders_list.item(selected_iid, 'tags')[0])
            
            table_name = self.orders_list.item(selected_iid, 'values')[0]
            self.order_items_frame_label.config(text=f"Cuenta Individual (Mesa: {table_name})")
            
            self.load_order_items(self.current_order_id)
        except Exception as e:
            messagebox.showerror("Error", f"No se pudo seleccionar la orden: {e}")

    def load_order_items(self, order_id):
        for item in self.order_items_tree.get_children():
            self.order_items_tree.delete(item)
            
        total = 0
        try:
            items = self.db.get_items_for_order(order_id)
            for item in items:
                # item[0] es item_id
                item_id, name, qty, price, component_id = item
                item_total = qty * price
                total += item_total
                
                self.order_items_tree.insert('', 'end', iid=item_id, tags=(item_id,), 
                                             values=(name, qty, self.format_price(price), self.format_price(item_total)))
        except Exception as e:
            messagebox.showerror("Error", f"No se pudieron cargar los items de la orden: {e}")
        
        self.current_order_total = total
        self.total_var_tables.set(self.format_price(total))

    def create_new_order(self):
        table_name = simpledialog.askstring("Nueva Mesa", "Ingrese el nombre de la mesa o cliente:", parent=self.root)
        if table_name:
            try:
                self.db.create_open_order(table_name)
                self.load_open_orders()
            except sqlite3.IntegrityError:
                messagebox.showerror("Error", f"La mesa '{table_name}' ya existe.", parent=self.root)
            except Exception as e:
                messagebox.showerror("Error", f"No se pudo crear la mesa: {e}", parent=self.root)

    def delete_selected_order(self):
        if not self.current_order_id:
            messagebox.showwarning("Advertencia", "Seleccione una mesa para eliminar.")
            return
            
        table_name = self.orders_list.item(self.orders_list.selection()[0], 'values')[0]
        
        confirm = messagebox.askyesno("Confirmar Eliminación", 
                                      f"¿Está seguro de que desea eliminar la mesa '{table_name}'?\n"
                                      "Esta acción no se puede deshacer y borrará todos sus productos.",
                                      parent=self.root)
        
        if confirm:
            try:
                self.db.delete_open_order(self.current_order_id)
                self.load_open_orders()
                # Limpiar la vista de items
                self.on_order_select(None)
            except Exception as e:
                messagebox.showerror("Error", f"No se pudo eliminar la mesa: {e}")

    def remove_from_order(self):
        try:
            selected_item_iid = self.order_items_tree.selection()[0]
            item_id = int(self.order_items_tree.item(selected_item_iid, 'tags')[0])
            
            self.db.remove_item_from_order_db(item_id)
            self.load_order_items(self.current_order_id) 
            self.load_open_orders() # Recargar totales en la lista de mesas

        except IndexError:
            messagebox.showwarning("Advertencia", "Seleccione un producto de la cuenta para eliminar.")
        except Exception as e:
            messagebox.showerror("Error", f"No se pudo actualizar la cuenta: {e}")

    def close_order(self):
        if not self.current_order_id:
            messagebox.showwarning("Sin Orden", "Seleccione la mesa que desea cerrar y pagar.")
            return

        cart_items = []
        try:
            items_db = self.db.get_items_for_order(self.current_order_id)
            if not items_db:
                messagebox.showwarning("Cuenta Vacía", "Esta mesa no tiene productos. Puede 'Eliminar Mesa' si fue un error.")
                return

            for item in items_db:
                item_id, name, qty, price, component_id = item
                # Necesitamos el product_id original
                original_product_id = self.db.get_product_id_for_order_item(item_id)
                
                cart_items.append({
                    'name': name,
                    'quantity': qty,
                    'price': price,
                    'id': original_product_id,
                    'component_id': component_id
                })
        except Exception as e:
            messagebox.showerror("Error", f"No se pudieron recuperar los items de la cuenta: {e}")
            return
            
        try:
            total = self.current_order_total
            payment_str = self.payment_var_tables.get().replace('.', '').replace(',', '')
            
            if not payment_str:
                messagebox.showwarning("Pago Faltante", "Debe ingresar el monto del pago.")
                return

            payment = float(payment_str)
            
            if payment < total:
                messagebox.showwarning("Pago Insuficiente", f"El pago ({self.format_price(payment)}) es menor que el total ({self.format_price(total)}).")
                return
                
            change = payment - total

        except ValueError:
            messagebox.showerror("Error de Formato", "El monto del pago no es válido.")
            return
            
        payment_method = self.payment_method_tables.get()
        table_name = self.orders_list.item(self.orders_list.selection()[0], 'values')[0]

        confirm = messagebox.askyesno("Confirmar Pago de Mesa",
                                      f"Mesa: {table_name}\n"
                                      f"Total: {self.format_price(total)}\n"
                                      f"Pago: {self.format_price(payment)} ({payment_method})\n"
                                      f"Cambio: {self.format_price(change)}\n\n"
                                      "¿Desea cerrar esta mesa y registrar la venta?")
        if not confirm:
            return

        try:
            # --- INICIO DE LA CORRECCIÓN ---
            # Se pasa self.VIRTUAL_PRODUCTS a la función de la base de datos
            sale_id = self.db.record_sale(total, payment, change, cart_items, payment_method, table_name, self.VIRTUAL_PRODUCTS)
            # --- FIN DE LA CORRECCIÓN ---
            
            # Si la venta fue exitosa, borrar la orden abierta
            self.db.delete_open_order(self.current_order_id)
            
            messagebox.showinfo("Venta Exitosa", f"Venta de Mesa '{table_name}' registrada con éxito.\nCambio: {self.format_price(change)}")
            
            # Limpiar todo
            self.payment_var_tables.set("")
            self.payment_method_tables.set("Efectivo")
            self.load_open_orders()
            self.on_order_select(None) # Limpia la vista de items

            # Recargar listas de productos en otras pestañas
            self.load_product_list()
            self.load_product_list_tables()
            self.load_products()
            
            # --- INICIO DE LA MODIFICACIÓN (NO SALTAR A FACTURAS) ---
            # self.show_invoice_details(sale_id)
            # self.load_invoices()
            # --- FIN DE LA MODIFICACIÓN ---

        except ValueError as ve:
            messagebox.showerror("Error de Stock", f"No se pudo registrar la venta:\n{ve}")
        except Exception as e:
            messagebox.showerror("Error de Base de Datos", f"No se pudo registrar la venta:\n{e}")
            import traceback
            traceback.print_exc()

            
    # --- PESTAÑA: FACTURAS ---
    
    def setup_invoices_tab(self):
        main_frame = ttk.Frame(self.invoices_tab, padding="10")
        main_frame.pack(fill='both', expand=True)
        
        controls_frame = ttk.Frame(main_frame)
        controls_frame.pack(fill='x', pady=5)
        
        self.invoice_period_var = tk.StringVar(value='day')
        
        ttk.Label(controls_frame, text="Filtrar por período:", font=('Arial', 10, 'bold')).pack(side='left', padx=5)
        
        periods = [("Hoy", 'day'), ("Últimos 7 días", 'week'), ("Último mes", 'month'), ("Último año", 'year'), ("Todas", 'all')]
        for text, value in periods:
            ttk.Radiobutton(controls_frame, text=text, variable=self.invoice_period_var, value=value, command=self.load_invoices).pack(side='left', padx=5)

        ttk.Button(controls_frame, text="Recargar", command=self.load_invoices, style="Gestion.TButton").pack(side='left', padx=10)
        
        paned = ttk.PanedWindow(main_frame, orient=tk.HORIZONTAL)
        paned.pack(fill='both', expand=True, pady=5)
        
        left_frame = ttk.Frame(paned, width=600)
        paned.add(left_frame, weight=3)
        
        right_frame = ttk.Frame(paned, width=400)
        paned.add(right_frame, weight=2)

        invoices_frame = ttk.LabelFrame(left_frame, text="Facturas")
        # Modificación: Añadir padding inferior
        invoices_frame.pack(fill='both', expand=True, pady=(0, 5))

        self.invoices_tree = ttk.Treeview(invoices_frame, columns=('id', 'date', 'table', 'total', 'payment', 'change', 'method', 'items'), show='headings')
        self.invoices_tree.heading('id', text='ID')
        self.invoices_tree.heading('date', text='Fecha')
        self.invoices_tree.heading('table', text='Mesa/Venta')
        self.invoices_tree.heading('total', text='Total')
        self.invoices_tree.heading('payment', text='Pagó')
        self.invoices_tree.heading('change', text='Cambio')
        self.invoices_tree.heading('method', text='Método')
        self.invoices_tree.heading('items', text='Items')
        
        self.invoices_tree.column('id', width=40, anchor='center')
        self.invoices_tree.column('date', width=130)
        self.invoices_tree.column('table', width=100)
        self.invoices_tree.column('total', width=90, anchor='e')
        self.invoices_tree.column('payment', width=90, anchor='e')
        self.invoices_tree.column('change', width=90, anchor='e')
        self.invoices_tree.column('method', width=80, anchor='center')
        self.invoices_tree.column('items', width=200)

        self.invoices_tree.pack(fill='both', expand=True, padx=5, pady=5)
        self.invoices_tree.bind('<<TreeviewSelect>>', self.on_invoice_select)
        
        # --- INICIO DE LA MODIFICACIÓN: Total de Ventas ---
        # Frame para el total de ventas
        right_total = ttk.Frame(controls_frame)
        right_total.pack(side='right', padx=5)
        # Inicializar la variable
        self.total_sales_var = tk.StringVar(value=self.format_price(0))
        
        ttk.Label(right_total, text="Total de Ventas (Periodo):", font=('Arial', 16, 'bold')).pack(side='left', padx=5)
        ttk.Label(right_total, textvariable=self.total_sales_var, font=('Arial', 16, 'bold'), relief="sunken", anchor="e", padding=(5,5)).pack(side='right', padx=5)
        # --- FIN DE LA MODIFICACIÓN ---

        
        # --- Frame de Detalles (Derecha) ---
        details_frame = ttk.LabelFrame(right_frame, text="Detalles de la Factura")
        details_frame.pack(fill='both', expand=True)
        
        self.invoice_details_text = tk.Text(details_frame, wrap='word',width=20, height=10, font=('Arial', 12), state=tk.DISABLED, relief="flat", background=self.root.cget('bg'))
        self.invoice_details_text.pack(fill='both', expand=True, padx=10, pady=10)
        
        ttk.Button(right_frame, text="Anular Factura Seleccionada", command=self.cancel_invoice, style="Peligro.TButton").pack(fill='x', padx=5, pady=5)


    def load_invoices(self):
        for item in self.invoices_tree.get_children():
            self.invoices_tree.delete(item)
        
        period = self.invoice_period_var.get()
        
        # --- INICIO MODIFICACIÓN: Inicializar total ---
        total_sales = 0.0
        # --- FIN MODIFICACIÓN ---
        
        try:
            invoices = self.db.get_sales(period)
            for inv in invoices:
                (id, date, total, payment, change, payment_method, table_name, items_str) = inv
                
                # --- INICIO MODIFICACIÓN: Sumar al total ---
                total_sales += total
                # --- FIN MODIFICACIÓN ---
                
                formatted_items = items_str.replace('\n', ', ') if items_str else "N/A"
                
                self.invoices_tree.insert('', 'end', iid=id, values=(
                    id,
                    date,
                    table_name if table_name else "N/A",
                    self.format_price(total),
                    self.format_price(payment),
                    self.format_price(change),
                    payment_method,
                    formatted_items
                ))
            
            # --- INICIO MODIFICACIÓN: Actualizar Label del total ---
            if hasattr(self, 'total_sales_var'):
                self.total_sales_var.set(self.format_price(total_sales))
            # --- FIN MODIFICACIÓN ---
            
            # Limpiar detalles
            self.invoice_details_text.config(state=tk.NORMAL)
            self.invoice_details_text.delete('1.0', tk.END)
            self.invoice_details_text.insert('1.0', "Seleccione una factura para ver los detalles.")
            self.invoice_details_text.config(state=tk.DISABLED)

        except Exception as e:
            messagebox.showerror("Error", f"No se pudieron cargar las facturas: {e}")
            # --- INICIO MODIFICACIÓN: Resetear total si hay error ---
            if hasattr(self, 'total_sales_var'):
                self.total_sales_var.set(self.format_price(0))
            # --- FIN MODIFICACIÓN ---
            
    def on_invoice_select(self, event):
        try:
            if not self.invoices_tree.selection():
                return
            selected_iid = self.invoices_tree.selection()[0]
            self.show_invoice_details(selected_iid)
        except Exception as e:
            messagebox.showerror("Error", f"No se pudieron cargar los detalles: {e}")

    def show_invoice_details(self, sale_id):
        try:
            details_str = self.db.get_sale_details_formatted(sale_id)
            
            self.invoice_details_text.config(state=tk.NORMAL)
            self.invoice_details_text.delete('1.0', tk.END)
            self.invoice_details_text.insert('1.0', details_str)
            self.invoice_details_text.config(state=tk.DISABLED)
            
        except Exception as e:
            messagebox.showerror("Error", f"No se pudo obtener el detalle de la factura {sale_id}: {e}")
            self.invoice_details_text.config(state=tk.NORMAL)
            self.invoice_details_text.delete('1.0', tk.END)
            self.invoice_details_text.insert('1.0', f"Error al cargar factura {sale_id}.")
            self.invoice_details_text.config(state=tk.DISABLED)

    def cancel_invoice(self):
        try:
            if not self.invoices_tree.selection():
                messagebox.showwarning("Advertencia", "Seleccione una factura para anular.")
                return
            
            selected_iid = self.invoices_tree.selection()[0]
            sale_id = int(selected_iid)
            
            confirm = messagebox.askyesno("Confirmar Anulación",
                                          f"¿Está seguro de que desea anular la Factura ID: {sale_id}?\n\n"
                                          "¡ATENCIÓN! Esta acción devolverá el stock de los productos vendidos (incluyendo ingredientes de recetas y componentes de micheladas) y eliminará la factura permanentemente.\n\n"
                                          "Esta acción NO se puede deshacer.",
                                          parent=self.root)
            if not confirm:
                return

            self.db.cancel_sale_and_restock(sale_id)
            
            messagebox.showinfo("Éxito", f"Factura {sale_id} anulada y stock devuelto con éxito.")
            
            self.load_invoices()
            
            # Recargar listas de productos en otras pestañas
            self.load_product_list()
            if hasattr(self, 'products_list_tables'):
                 self.load_product_list_tables()
            self.load_products()

        except ValueError as ve:
             messagebox.showerror("Error de Anulación", f"No se pudo anular la factura: {ve}")
        except Exception as e:
            messagebox.showerror("Error", f"Ocurrió un error al anular la factura: {e}")
            import traceback
            traceback.print_exc()

            
    # --- PESTAÑA: INVENTARIO ---

    def setup_inventory_tab(self):
        inventory_frame = ttk.Frame(self.inventory_tab)
        inventory_frame.pack(fill='both', expand=True, padx=5, pady=5)
        
        button_frame = ttk.Frame(inventory_frame)
        button_frame.pack(fill='x', padx=5, pady=5)
        
        ttk.Button(button_frame, text="Agregar Producto", command=self.add_product, style="Gestion.TButton").pack(side='left', padx=5)
        ttk.Button(button_frame, text="Editar Producto", command=self.edit_product, style="Gestion.TButton").pack(side='left', padx=5)
        ttk.Button(button_frame, text="Eliminar Producto", command=self.delete_product, style="Peligro.TButton").pack(side='left', padx=5)
        ttk.Button(button_frame, text="Ver/Editar Recetas", command=self.manage_recipes, style="Gestion.TButton").pack(side='left', padx=5)
        
        self.inventory_tree = ttk.Treeview(inventory_frame, columns=('id', 'name', 'stock', 'cost_price', 'sale_price'), show='headings')
        self.inventory_tree.heading('id', text='ID')
        self.inventory_tree.heading('name', text='Producto')
        self.inventory_tree.heading('stock', text='Stock')
        self.inventory_tree.heading('cost_price', text='Costo')
        self.inventory_tree.heading('sale_price', text='Precio Venta')
        
        self.inventory_tree.column('id', width=1, anchor='center')
        self.inventory_tree.column('name', width=300)
        self.inventory_tree.column('stock', width=100, anchor='center')
        self.inventory_tree.column('cost_price', width=100, anchor='e')
        self.inventory_tree.column('sale_price', width=100, anchor='e')
        
        self.inventory_tree.pack(fill='both', expand=True, padx=5, pady=5)
        
        self.load_products()

    def load_products(self):
        for item in self.inventory_tree.get_children():
            self.inventory_tree.delete(item)
        try:
            products = self.db.get_all_products()
            for product in products:
                # product[2] es el stock
                stock_display = "N/A" if product[1] in self.VIRTUAL_PRODUCTS else product[2]
                
                self.inventory_tree.insert('', 'end', iid=product[0], values=(
                    product[0], 
                    product[1], 
                    stock_display, 
                    self.format_price(product[3]), 
                    self.format_price(product[4])
                ))
        except Exception as e:
            messagebox.showerror("Error", f"No se pudieron cargar los productos: {e}")

    def add_product(self):
        ProductDialog(self.root, self.db, self.load_products, self.VIRTUAL_PRODUCTS)

    def edit_product(self):
        try:
            selected_item_iid = self.inventory_tree.selection()[0]
            product_id = int(selected_item_iid)
            product_data = self.db.get_product(product_id)
            if product_data:
                ProductDialog(self.root, self.db, self.load_products, self.VIRTUAL_PRODUCTS, product_data)
        except IndexError:
            messagebox.showwarning("Advertencia", "Seleccione un producto para editar.")
        except Exception as e:
            messagebox.showerror("Error", f"No se pudo editar el producto: {e}")

    def delete_product(self):
        try:
            selected_item_iid = self.inventory_tree.selection()[0]
            product_id = int(selected_item_iid)
            product_name = self.inventory_tree.item(selected_item_iid)['values'][1]
            
            if product_name in self.VIRTUAL_PRODUCTS:
                 messagebox.showerror("Error", f"El producto '{product_name}' es un producto virtual y no puede ser eliminado.")
                 return
            
            confirm = messagebox.askyesno("Confirmar", f"¿Está seguro de que desea eliminar el producto '{product_name}' (ID: {product_id})?")
            if confirm:
                self.db.delete_product(product_id)
                self.load_products()
        except IndexError:
            messagebox.showwarning("Advertencia", "Seleccione un producto para eliminar.")
        except Exception as e:
            messagebox.showerror("Error", f"No se pudo eliminar el producto: {e}")

    # --- DIÁLOGO DE GESTIÓN DE RECETAS ---
    
    def manage_recipes(self):
        RecipeDialog(self.root, self.db, self.VIRTUAL_PRODUCTS)


# --- DIÁLOGO PARA PRODUCTOS (AÑADIR/EDITAR) ---

class ProductDialog:
    def __init__(self, parent, db, callback, virtual_products, product_data=None):
        self.parent = parent
        self.db = db
        self.callback = callback
        self.VIRTUAL_PRODUCTS = virtual_products 
        self.product_data = product_data 

        self.dialog = tk.Toplevel(parent)
        self.dialog.title("Gestionar Producto")
        self.dialog.transient(parent)
        self.dialog.grab_set()

        self.name_var = tk.StringVar()
        self.stock_var = tk.StringVar()
        self.cost_price_var = tk.StringVar()
        self.sale_price_var = tk.StringVar()
        self.is_virtual_var = tk.BooleanVar(value=False)

        frame = ttk.Frame(self.dialog, padding="10")
        frame.pack(fill='both', expand=True)

        ttk.Label(frame, text="Nombre:").grid(row=0, column=0, sticky='w', padx=5, pady=5)
        self.name_entry = ttk.Entry(frame, textvariable=self.name_var, width=40)
        self.name_entry.grid(row=0, column=1, padx=5, pady=5)

        ttk.Label(frame, text="Stock:").grid(row=1, column=0, sticky='w', padx=5, pady=5)
        self.stock_entry = ttk.Entry(frame, textvariable=self.stock_var, width=40)
        self.stock_entry.grid(row=1, column=1, padx=5, pady=5)
        
        self.virtual_check = ttk.Checkbutton(frame, text="Es producto virtual (Stock N/A)", 
                                             variable=self.is_virtual_var, 
                                             command=self.toggle_virtual)
        self.virtual_check.grid(row=2, column=1, sticky='w', padx=5, pady=5)

        ttk.Label(frame, text="Precio Costo:").grid(row=3, column=0, sticky='w', padx=5, pady=5)
        self.cost_price_entry = ttk.Entry(frame, textvariable=self.cost_price_var, width=40)
        self.cost_price_entry.grid(row=3, column=1, padx=5, pady=5)

        ttk.Label(frame, text="Precio Venta:").grid(row=4, column=0, sticky='w', padx=5, pady=5)
        self.sale_price_entry = ttk.Entry(frame, textvariable=self.sale_price_var, width=40)
        self.sale_price_entry.grid(row=4, column=1, padx=5, pady=5)
        
        button_frame = ttk.Frame(frame)
        button_frame.grid(row=5, column=0, columnspan=2, pady=10)
        
        ttk.Button(button_frame, text="Guardar", command=self.save_product, style="Gestion.TButton").pack(side='left', padx=5)
        ttk.Button(button_frame, text="Cancelar", command=self.dialog.destroy, style="Peligro.TButton").pack(side='left', padx=5)

        if self.product_data:
            self.dialog.title("Editar Producto")
            self.name_var.set(self.product_data[1])
            
            if self.product_data[1] in self.VIRTUAL_PRODUCTS:
                self.is_virtual_var.set(True)
                self.stock_var.set("N/A")
                self.stock_entry.config(state=tk.DISABLED)
            else:
                self.stock_var.set(str(self.product_data[2]))
                
            self.cost_price_var.set(str(self.product_data[3]))
            self.sale_price_var.set(str(self.product_data[4]))
            
            # No se puede cambiar el nombre de un producto virtual especial
            if self.product_data[1] in self.VIRTUAL_PRODUCTS:
                self.name_entry.config(state=tk.DISABLED)
                self.virtual_check.config(state=tk.DISABLED)
        else:
             self.dialog.title("Agregar Producto")

    def toggle_virtual(self):
        if self.is_virtual_var.get():
            self.stock_var.set("N/A")
            self.stock_entry.config(state=tk.DISABLED)
        else:
            self.stock_var.set("0")
            self.stock_entry.config(state=tk.NORMAL)

    def save_product(self):
        try:
            name = self.name_var.get().strip()
            stock_str = self.stock_var.get().strip()
            cost_price = float(self.cost_price_var.get())
            sale_price = float(self.sale_price_var.get())

            if not name:
                messagebox.showerror("Error", "El nombre es obligatorio.", parent=self.dialog)
                return

            if self.is_virtual_var.get():
                stock = 0 
                # Si es un producto virtual nuevo (no uno existente), añadirlo a la lista
                if self.product_data is None or self.product_data[1] not in self.VIRTUAL_PRODUCTS:
                     if name not in self.VIRTUAL_PRODUCTS:
                        # Esta es una mala práctica, la lista VIRTUAL_PRODUCTS en InventorySystem
                        # no se actualizará. Esto solo afecta la visualización del stock.
                        # La lógica de venta depende de la lista en InventorySystem.
                        # TODO: Refactorizar para que la lista sea global o pasada correctamente.
                        print(f"Advertencia: {name} se guarda como virtual, pero debe añadirse a la lista VIRTUAL_PRODUCTS en main.py para funcionar correctamente en ventas.")
                        
                        # Por ahora, para la gestión de stock en esta ventana:
                        self.VIRTUAL_PRODUCTS.append(name) 
            else:
                 stock = int(stock_str)

            if self.product_data:
                # Actualizar
                product_id = self.product_data[0]
                self.db.update_product(product_id, name, stock, cost_price, sale_price)
            else:
                # Agregar
                self.db.add_product(name, stock, cost_price, sale_price)
            
            self.callback() # Recargar la lista de productos en la pestaña principal
            self.dialog.destroy()
            
        except ValueError:
            messagebox.showerror("Error", "El stock, costo y precio de venta deben ser números válidos.", parent=self.dialog)
        except Exception as e:
            messagebox.showerror("Error", f"No se pudo guardar el producto: {e}", parent=self.dialog)


# --- DIÁLOGO PARA RECETAS ---

class RecipeDialog:
    def __init__(self, parent, db, virtual_products):
        self.parent = parent
        self.db = db
        
        self.dialog = tk.Toplevel(parent)
        self.dialog.title("Gestionar Recetas")
        self.dialog.transient(parent)
        self.dialog.grab_set()
        
        self.all_products = self.db.get_all_products()
        
        # Filtrar productos: Recetas (productos virtuales) e Ingredientes (no virtuales)
        self.recipe_products = sorted(
            [p for p in self.all_products if p[1] in virtual_products], 
            key=lambda x: x[1]
        )
        self.ingredient_products = sorted(
            [p for p in self.all_products if p[1] not in virtual_products], 
            key=lambda x: x[1]
        )

        self.recipe_names = {p[1]: p[0] for p in self.recipe_products}
        self.ingredient_names = {p[1]: p[0] for p in self.ingredient_products}
        
        main_frame = ttk.Frame(self.dialog, padding="10")
        main_frame.pack(fill='both', expand=True)

        # --- Selección de Receta (Izquierda) ---
        recipe_frame = ttk.LabelFrame(main_frame, text="1. Seleccionar Receta")
        recipe_frame.grid(row=0, column=0, padx=5, pady=5, sticky='ns')
        
        ttk.Label(recipe_frame, text="Producto (Receta):").pack(padx=5, pady=5, anchor='w')
        self.selected_recipe_var = tk.StringVar()
        self.recipe_combo = ttk.Combobox(recipe_frame, textvariable=self.selected_recipe_var, 
                                         values=list(self.recipe_names.keys()), state="readonly", width=30)
        self.recipe_combo.pack(padx=5, pady=5, fill='x')
        self.recipe_combo.bind('<<ComboboxSelected>>', self.load_recipe_components)

        # --- Ingredientes de la Receta (Centro) ---
        components_frame = ttk.LabelFrame(main_frame, text="2. Ingredientes Actuales")
        components_frame.grid(row=0, column=1, padx=5, pady=5, sticky='ns')
        
        self.recipe_tree = ttk.Treeview(components_frame, columns=('name', 'quantity'), show='headings', height=8)
        self.recipe_tree.heading('name', text='Ingrediente')
        self.recipe_tree.heading('quantity', text='Cantidad Usada')
        self.recipe_tree.column('name', width=200)
        self.recipe_tree.column('quantity', width=100, anchor='center')
        self.recipe_tree.pack(padx=5, pady=5, fill='both', expand=True)
        
        ttk.Button(components_frame, text="Eliminar Ingrediente", command=self.remove_component, style="Peligro.TButton").pack(padx=5, pady=5, fill='x')

        # --- Añadir Ingrediente (Derecha) ---
        add_frame = ttk.LabelFrame(main_frame, text="3. Añadir Ingrediente")
        add_frame.grid(row=0, column=2, padx=5, pady=5, sticky='ns')
        
        ttk.Label(add_frame, text="Ingrediente:").pack(padx=5, pady=5, anchor='w')
        self.selected_ingredient_var = tk.StringVar()
        self.ingredient_combo = ttk.Combobox(add_frame, textvariable=self.selected_ingredient_var, 
                                             values=list(self.ingredient_names.keys()), state="readonly", width=30)
        self.ingredient_combo.pack(padx=5, pady=5, fill='x')
        
        ttk.Label(add_frame, text="Cantidad Necesaria:").pack(padx=5, pady=5, anchor='w')
        self.quantity_var = tk.StringVar(value="1")
        ttk.Entry(add_frame, textvariable=self.quantity_var, width=10).pack(padx=5, pady=5)
        
        ttk.Button(add_frame, text="Añadir/Actualizar Ingrediente", command=self.add_component, style="Gestion.TButton").pack(padx=5, pady=5, fill='x')
        
        ttk.Button(main_frame, text="Cerrar", command=self.dialog.destroy).grid(row=1, column=2, padx=5, pady=10, sticky='e')

    def load_recipe_components(self, event=None):
        for item in self.recipe_tree.get_children():
            self.recipe_tree.delete(item)
            
        recipe_name = self.selected_recipe_var.get()
        if not recipe_name:
            return
            
        try:
            recipe_product_id = self.recipe_names[recipe_name]
            components = self.db.get_recipe_components_details(recipe_product_id)
            
            for comp_id, comp_name, qty_needed in components:
                self.recipe_tree.insert('', 'end', iid=comp_id, values=(comp_name, qty_needed))
        except Exception as e:
            messagebox.showerror("Error", f"No se pudieron cargar los ingredientes: {e}", parent=self.dialog)

    def add_component(self):
        recipe_name = self.selected_recipe_var.get()
        ingredient_name = self.selected_ingredient_var.get()
        
        try:
            quantity = int(self.quantity_var.get())
            if quantity <= 0:
                raise ValueError("La cantidad debe ser positiva.")
        except ValueError as e:
            messagebox.showerror("Error", f"Cantidad no válida: {e}", parent=self.dialog)
            return

        if not recipe_name or not ingredient_name:
            messagebox.showwarning("Advertencia", "Debe seleccionar una receta y un ingrediente.", parent=self.dialog)
            return
            
        try:
            recipe_product_id = self.recipe_names[recipe_name]
            ingredient_product_id = self.ingredient_names[ingredient_name]
            
            self.db.add_or_update_recipe_component(recipe_product_id, ingredient_product_id, quantity)
            self.load_recipe_components()
            self.selected_ingredient_var.set("")
            self.quantity_var.set("1")
            
        except Exception as e:
            messagebox.showerror("Error", f"No se pudo añadir el ingrediente: {e}", parent=self.dialog)

    def remove_component(self):
        recipe_name = self.selected_recipe_var.get()
        
        try:
            selected_item_iid = self.recipe_tree.selection()[0]
            ingredient_id = int(selected_item_iid)
            ingredient_name = self.recipe_tree.item(selected_item_iid)['values'][0]
        except IndexError:
            messagebox.showwarning("Advertencia", "Seleccione un ingrediente de la lista para eliminar.", parent=self.dialog)
            return
            
        if not recipe_name:
            messagebox.showwarning("Advertencia", "Seleccione una receta.", parent=self.dialog)
            return
            
        confirm = messagebox.askyesno("Confirmar", 
                                      f"¿Quitar '{ingredient_name}' de la receta '{recipe_name}'?", 
                                      parent=self.dialog)
        
        if confirm:
            try:
                recipe_product_id = self.recipe_names[recipe_name]
                self.db.delete_recipe_component(recipe_product_id, ingredient_id)
                self.load_recipe_components()
            except Exception as e:
                messagebox.showerror("Error", f"No se pudo eliminar el ingrediente: {e}", parent=self.dialog)


# --- Punto de entrada de la aplicación ---
if __name__ == "__main__":
    try:
        root = tk.Tk()
        app = InventorySystem(root)
        root.mainloop()
    except Exception as e:
        import traceback
        error_msg = f"Error crítico al iniciar la aplicación:\n\n{traceback.format_exc()}"
        print(error_msg)
        # Intentar mostrar el error en un messagebox si tkinter aún funciona mínimamente
        try:
            root_err = tk.Tk()
            root_err.withdraw()
            messagebox.showerror("Error Crítico de Inicio", error_msg)
        except:
            pass
