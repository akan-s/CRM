# =============================================================================
# 0. LIBRARY IMPORTS
# =============================================================================
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog, filedialog
from tkcalendar import DateEntry # type: ignore
from datetime import datetime, timedelta
import os
import shutil
import webbrowser
import logging
import time
import locale
import re
import random 

# Data and Analysis Libraries (Matplotlib/Pandas usage reduced since reporting was removed)
import pandas as pd # type: ignore
import matplotlib.pyplot as plt # type: ignore
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg # type: ignore

# Enterprise Level Libraries
from sqlalchemy import create_engine, Column, Integer, String, Float, DateTime, Boolean, ForeignKey, event, func, inspect # type: ignore
from sqlalchemy.ext.declarative import declarative_base # type: ignore
from sqlalchemy.orm import sessionmaker, relationship # type: ignore
import bcrypt # type: ignore
import schedule # type: ignore
from reportlab.lib.pagesizes import A4 # type: ignore
from reportlab.pdfgen import canvas # type: ignore
from reportlab.lib import colors # type: ignore
from reportlab.pdfbase import pdfmetrics # type: ignore
from reportlab.pdfbase.ttfonts import TTFont # type: ignore

# =============================================================================
# 1. SYSTEM CONFIGURATION AND CONSTANTS
# =============================================================================

# --- Theme Definitions ---
THEMES = {
    "Default": {
        "primary": "#34495e", "secondary": "#2c3e50", "accent": "#1abc9c", 
        "success": "#2ecc71", "warning": "#f39c12", "danger": "#e74c3c", 
        "bg_light": "#ecf0f1", "white": "#ffffff", "text_dark": "#2d3436",
        "text_light": "#dfe6e9", "header_bg": "#3498db"
    },
    "Dark_Blue": {
        "primary": "#003366", "secondary": "#001f3f", "accent": "#7fdbff", 
        "success": "#2ecc40", "warning": "#ffdc00", "danger": "#ff4136", 
        "bg_light": "#aaaaaa", "white": "#ffffff", "text_dark": "#111111",
        "text_light": "#dfe6e9", "header_bg": "#0074d9"
    }
}
CURRENT_THEME_NAME = "Default"
THEME = THEMES[CURRENT_THEME_NAME]

# Folder Structure
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "erp_data_v12") 
REPORT_DIR = os.path.join(BASE_DIR, "reports_v12")
BACKUP_DIR = os.path.join(BASE_DIR, "backups")
LOG_FILE = os.path.join(BASE_DIR, "system.log")
DB_FILE = os.path.join(DATA_DIR, "erp_v12.db") 
INVOICE_DIR = os.path.join(REPORT_DIR, "invoices")
CONFIG_FILE = os.path.join(DATA_DIR, "config.ini")

# Create Required Folders
for d in [DATA_DIR, REPORT_DIR, BACKUP_DIR, INVOICE_DIR]:
    os.makedirs(d, exist_ok=True)

# Logging Settings
logging.basicConfig(
    filename=LOG_FILE,
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)

# --- PERMISSION AND ROLE DEFINITIONS ---
ROLE_RANKS = {
    "Admin": 5,           
    "Finance": 4,         
    "Inventory": 3,       
    "Sales_Manager": 2,   
    "Sales_Staff": 1      
}
def check_permission(user_rank, required_rank):
    """Compare user rank with required minimum rank."""
    return user_rank >= required_rank
    
# PDF Font Support
try:
    PDF_FONT = 'Arial' 
    pdfmetrics.registerFont(TTFont(PDF_FONT, 'arial.ttf')) 
except:
    PDF_FONT = 'Helvetica'
    logging.warning("Arial font not found, PDF may have character encoding issues.")


# =============================================================================
# 1.1. CONFIGURATION MANAGEMENT
# =============================================================================

def load_config():
    """Load configuration settings from configuration file."""
    global CURRENT_THEME_NAME, THEME
    config = {"lang": "en", "theme": "Default"}
    try:
        with open(CONFIG_FILE, 'r') as f:
            for line in f:
                if '=' in line:
                    key, value = line.strip().split('=', 1)
                    config[key.lower()] = value
        
        if config["theme"] in THEMES:
            CURRENT_THEME_NAME = config["theme"]
            THEME = THEMES[CURRENT_THEME_NAME]
        else:
            logging.warning(f"Undefined theme name: {config['theme']}. Using default.")
            
    except FileNotFoundError:
        logging.info("Config file not found, using default settings.")
    except Exception as e:
        logging.error(f"Config loading error: {e}")
        
    return config

def save_config(config):
    """Save settings to configuration file."""
    try:
        with open(CONFIG_FILE, 'w') as f:
            for key, value in config.items():
                f.write(f"{key}={value}\n")
        return True
    except Exception as e:
        logging.error(f"Config saving error: {e}")
        return False

CONFIG = load_config()

# =============================================================================
# 2. DATABASE AND ORM MODELS (SQLAlchemy)
# =============================================================================

Base = declarative_base()
ENGINE = create_engine(f'sqlite:///{DB_FILE}')

class User(Base):
    __tablename__ = 'users'
    id = Column(Integer, primary_key=True)
    username = Column(String(50), unique=True, nullable=False)
    employee_id = Column(String(20), unique=True, nullable=False)
    password_hash = Column(String(128), nullable=False)
    role = Column(String(50), default='Sales_Staff')
    rank = Column(Integer, default=1) 
    is_active = Column(Boolean, default=True)
    last_login = Column(DateTime)
    created_at = Column(DateTime, default=datetime.now)

    def set_password(self, password):
        self.password_hash = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')

    def check_password(self, password):
        return bcrypt.checkpw(password.encode('utf-8'), self.password_hash.encode('utf-8'))

class Product(Base):
    __tablename__ = 'products'
    id = Column(Integer, primary_key=True)
    name = Column(String(100), unique=True, nullable=False)
    sku = Column(String(50), unique=True)
    cost = Column(Float, default=0.0)
    price = Column(Float, default=0.0)
    stock_qty = Column(Integer, default=0)
    reorder_point = Column(Integer, default=10)
    last_updated = Column(DateTime, default=datetime.now, onupdate=datetime.now)

class Customer(Base):
    __tablename__ = 'customers'
    id = Column(Integer, primary_key=True)
    name = Column(String(100), nullable=False)
    contact_person = Column(String(100))
    email = Column(String(100), unique=True)
    phone = Column(String(50))
    address = Column(String(255))
    sales_rep_id = Column(Integer, ForeignKey('users.id'), nullable=True)

class SaleTransaction(Base):
    __tablename__ = 'sales_transactions'
    id = Column(Integer, primary_key=True)
    date = Column(DateTime, default=datetime.now)
    product_id = Column(Integer, ForeignKey('products.id'))
    qty = Column(Integer, nullable=False)
    unit_price = Column(Float, nullable=False)
    unit_cost = Column(Float, nullable=False)
    revenue = Column(Float)
    profit = Column(Float)
    customer_id = Column(Integer, ForeignKey('customers.id'), nullable=True)

    product = relationship("Product")
    customer = relationship("Customer")

    @staticmethod
    def calculate_metrics(mapper, connection, target):
        target.revenue = target.qty * target.unit_price
        target.profit = target.qty * (target.unit_price - target.unit_cost)

event.listen(SaleTransaction, 'before_insert', SaleTransaction.calculate_metrics)
event.listen(SaleTransaction, 'before_update', SaleTransaction.calculate_metrics)


class FinancialRecord(Base):
    __tablename__ = 'financial_records'
    id = Column(Integer, primary_key=True)
    date = Column(DateTime, default=datetime.now)
    type = Column(String(10)) # 'INCOME' or 'EXPENSE'
    category = Column(String(50)) # 'Rent', 'Salary', 'Investment', 'Invoice', 'Sales Income'
    amount = Column(Float)
    description = Column(String(255))


# =============================================================================
# 3. CORE: DATABASE MANAGEMENT AND AUTHENTICATION
# =============================================================================

class DatabaseManager:
    """Central class managing all database operations using SQLAlchemy."""
    def __init__(self):
        self.Session = sessionmaker(bind=ENGINE)
        self.session = self.Session()
        self.initialize_db()
        logging.info("Database manager initialized.")

    def initialize_db(self):
        """Create all tables and add default user."""
        if not inspect(ENGINE).get_table_names():
            Base.metadata.create_all(ENGINE)
            self.check_default_user()
            logging.info("Database schema and tables created.")
        else:
            self.check_default_user()
            logging.info("Existing database schema used.")

        
    def check_default_user(self):
        """Add default admin user if no Admin exists in system."""
        if self.session.query(User).filter_by(role='Admin').count() == 0:
            admin = User(username='admin', employee_id='99999', role='Admin', rank=ROLE_RANKS['Admin'])
            admin.set_password('123456') # Default Admin Password
            self.session.add(admin)
            self.session.commit()
            logging.warning("Default 'admin' user created.")

    # --- CRUD Methods ---
    def add_data(self, instance):
        try:
            self.session.add(instance)
            self.session.commit()
            return True
        except Exception as e:
            self.session.rollback()
            logging.error(f"Data insertion error: {e}")
            messagebox.showerror("Database Error", f"Data could not be added: {e}")
            return False

    def update_data(self):
        try:
            self.session.commit()
            return True
        except Exception as e:
            self.session.rollback()
            logging.error(f"Data update error: {e}")
            messagebox.showerror("Database Error", f"Data could not be updated: {e}")
            return False
            
    def delete_data(self, instance):
        try:
            self.session.delete(instance)
            self.session.commit()
            return True
        except Exception as e:
            self.session.rollback()
            logging.error(f"Data deletion error: {e}")
            messagebox.showerror("Database Error", f"Data could not be deleted: {e}")
            return False

    # --- Query Methods ---
    def get_user_by_employee_id(self, employee_id): 
        return self.session.query(User).filter_by(employee_id=employee_id).first()

    def get_all_products(self):
        return self.session.query(Product).order_by(Product.name).all()
        
    def get_product_by_id(self, product_id):
        return self.session.query(Product).filter_by(id=product_id).first()

    def get_product_by_name(self, name):
        return self.session.query(Product).filter_by(name=name).first()

    def get_sales_transactions(self):
        return self.session.query(SaleTransaction).order_by(SaleTransaction.date.desc()).all()
    
    def get_all_customers(self):
        return self.session.query(Customer).order_by(Customer.name).all()

    def get_all_users(self): 
        return self.session.query(User).all()
        
    def get_financial_records(self):
        return self.session.query(FinancialRecord).order_by(FinancialRecord.date.desc()).all()

    def get_data_for_reports(self, model):
        """Return all data as Dataframe for reporting."""
        if model == 'sales':
            stmt = self.session.query(
                SaleTransaction.id,
                SaleTransaction.date,
                SaleTransaction.qty,
                SaleTransaction.unit_price,
                SaleTransaction.unit_cost,
                SaleTransaction.revenue,
                SaleTransaction.profit,
                Product.name.label('product_name'),
                Customer.name.label('customer_name')
            ).join(Product, SaleTransaction.product_id == Product.id).outerjoin(Customer, SaleTransaction.customer_id == Customer.id).statement
            return pd.read_sql(stmt, self.ENGINE)
            
        elif model == 'products':
            return pd.read_sql(self.session.query(Product).statement, self.ENGINE)
        elif model == 'finance':
            return pd.read_sql(self.session.query(FinancialRecord).statement, self.ENGINE)
        return pd.DataFrame()


class AuthManager:
    """Manage user login, logout, and authorization checks."""
    def __init__(self, db_manager):
        self.db = db_manager
        self.current_user = None

    def login(self, employee_id, password): 
        user = self.db.get_user_by_employee_id(employee_id)
        if user and user.check_password(password) and user.is_active:
            self.current_user = user
            self.current_user.last_login = datetime.now()
            self.db.update_data()
            logging.info(f"User login successful: {user.username} (ID: {employee_id})")
            return True
        logging.warning(f"User login failed: ID {employee_id}")
        return False

    def logout(self):
        self.current_user = None
        logging.info("User logged out.")

    def is_logged_in(self):
        return self.current_user is not None

    def has_permission(self, required_rank):
        """Rank based access control."""
        if not self.is_logged_in(): return False
        return check_permission(self.current_user.rank, required_rank)

    def get_user_by_id(self, user_id):
        return self.db.session.query(User).filter_by(id=user_id).first()


# =============================================================================
# 4. MODULE MANAGERS (BUSINESS LOGIC)
# =============================================================================

class SystemManager:
    """Backup/Restore and Settings Management."""
    def __init__(self, db):
        self.db = db
        
    def create_manual_backup(self):
        """Create full database backup."""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_path = os.path.join(BACKUP_DIR, f"backup_{timestamp}.db")
        
        self.db.session.close() # Close session to prevent SQLite locking
        
        try:
            shutil.copy2(DB_FILE, backup_path)
            messagebox.showinfo("Successful", f"Backup completed:\n{backup_path}")
            logging.info("Manual backup created.")
            return True, backup_path
        except Exception as e:
            messagebox.showerror("Error", f"Backup error: {e}. Please close ERP and try again.")
            logging.error(f"Manual backup error: {e}")
            return False, str(e)
        finally:
            self.db.session = self.db.Session() # Reopen session

    def restore_backup(self):
        """Restore database from backup."""
        backup_file = filedialog.askopenfilename(
            initialdir=BACKUP_DIR,
            title="Select Backup File to Restore",
            filetypes=(("Database files", "*.db"), ("All files", "*.*"))
        )
        
        if not backup_file: return False, "Operation cancelled."

        if not messagebox.askyesno("Confirm", f"Are you sure you want to restore '{os.path.basename(backup_file)}'? Current data will be overwritten!"):
            return False, "Restore cancelled."
            
        self.db.session.close() # Close session to prevent SQLite locking

        try:
            shutil.copy2(backup_file, DB_FILE)
            messagebox.showinfo("Successful", "Database successfully restored. Application will restart.")
            logging.warning(f"Database restored from: {backup_file}")
            return True, "Restore successful."
        except Exception as e:
            messagebox.showerror("Error", f"Restore error: {e}")
            logging.error(f"Restore error: {e}")
            return False, str(e)
        finally:
            self.db.session = self.db.Session() # Reopen session
            
class InventoryManager:
    """Stock and Inventory Business Logic."""
    def __init__(self, db):
        self.db = db
        logging.info("Inventory Module loaded.")

    def create_product(self, name, sku, cost, price, stock):
        try:
            cost, price = float(cost), float(price)
            stock = int(stock)
            if not name or not sku: return False, "Name and SKU cannot be empty."
            if cost < 0 or price < 0 or stock < 0: return False, "Price, Cost, and Stock cannot be negative."
            
            if self.db.get_product_by_name(name): return False, "Product name already exists."
            if self.db.session.query(Product).filter_by(sku=sku).first(): return False, "SKU already exists."
            
            new_product = Product(name=name, sku=sku, cost=cost, price=price, stock_qty=stock)
            self.db.add_data(new_product)
            return True, "Product saved successfully."
        except ValueError:
            return False, "Numeric fields (Cost, Price, Stock) are invalid."
        except Exception as e:
            return False, f"Unexpected Error: {e}"

    def update_stock_after_sale(self, product_id, qty):
        product = self.db.session.query(Product).filter_by(id=product_id).first()
        if not product or product.stock_qty < qty:
            return False
        product.stock_qty -= qty
        self.db.update_data()
        return True

class SalesManager:
    """Sales Operations and Transaction Recording."""
    def __init__(self, db, inv_manager):
        self.db = db
        self.inventory_manager = inv_manager
        logging.info("Sales Module loaded.")

    def record_sale(self, product_id, qty, customer_id=None):
        try:
            qty = int(qty)
            product = self.db.get_product_by_id(product_id)
            
            if not product: return False, "Product not found."
            if qty <= 0: return False, "Sale quantity must be greater than 0."
            if product.stock_qty < qty: return False, f"Insufficient Stock. Stock available: {product.stock_qty} units."
            
            # 1. Deduct from stock
            if not self.inventory_manager.update_stock_after_sale(product_id, qty):
                return False, "Stock could not be updated."
                
            # 2. Create sale record
            new_sale = SaleTransaction(
                product_id=product_id,
                qty=qty,
                unit_price=product.price,
                unit_cost=product.cost,
                customer_id=customer_id
            )
            self.db.add_data(new_sale)
            
            # 3. Auto add financial record
            fin_record = FinancialRecord(
                date=datetime.now(),
                type='INCOME',
                category='Sales Income',
                amount=new_sale.revenue,
                description=f"{product.name} ({qty} units) sale."
            )
            self.db.add_data(fin_record)
            
            return True, f"Sale successful. Sale ID: {new_sale.id}"
        except ValueError:
            return False, "Quantity must be numeric."
        except Exception as e:
            return False, f"Unexpected Error: {e}"

class FinanceManager:
    """Financial Analysis and KPI Calculations."""
    def __init__(self, db):
        self.db = db
        logging.info("Finance Module loaded.")

    def calculate_revenue(self):
        return self.db.session.query(func.sum(SaleTransaction.revenue)).scalar() or 0.0

    def calculate_profit(self):
        return self.db.session.query(func.sum(SaleTransaction.profit)).scalar() or 0.0

    def add_finance_record(self, record_type, amount, category, description):
        try:
            amount = float(amount)
            if amount <= 0: return False, "Amount must be greater than 0."
            if record_type not in ['INCOME', 'EXPENSE']: return False, "Type must be 'INCOME' or 'EXPENSE'."
            
            new_record = FinancialRecord(
                date=datetime.now(),
                type=record_type,
                category=category,
                amount=amount,
                description=description
            )
            self.db.add_data(new_record)
            return True, "Financial record added successfully."
        except ValueError:
            return False, "Amount must be numeric."
        except Exception as e:
            return False, f"Error: {e}"
            
        
class CrmManager:
    """Customer Relationship Management."""
    def __init__(self, db):
        self.db = db
        logging.info("CRM Module loaded.")

    def create_customer(self, name, email, phone, contact_person=""):
        if not name or not re.match(r"[^@]+@[^@]+\.[^@]+", email):
            return False, "Enter valid Name and Email."
        
        if self.db.session.query(Customer).filter_by(email=email).first():
             return False, "This email address is already registered."

        new_customer = Customer(name=name, email=email, phone=phone, contact_person=contact_person)
        self.db.add_data(new_customer)
        return True, "Customer saved successfully."
        
class HrManager:
    """Human Resources and User Management."""
    def __init__(self, db):
        self.db = db
        logging.info("HR Module loaded.")

    def get_user_count(self):
        return self.db.session.query(User).filter_by(is_active=True).count()

    def register_new_user(self, username, employee_id, password, role):
        if not username or not employee_id or not password or not role:
            return False, "Fill in all fields."
            
        if self.db.get_user_by_employee_id(employee_id):
            return False, "Employee ID already registered."
            
        if self.db.session.query(User).filter_by(username=username).first():
            return False, "Username already registered."

        try:
            rank = ROLE_RANKS.get(role, 1) # If role doesn't exist, use lowest rank
            new_user = User(username=username, employee_id=employee_id, role=role, rank=rank)
            new_user.set_password(password)
            self.db.add_data(new_user)
            return True, "User saved successfully."
        except Exception as e:
            return False, f"User registration error: {e}"
        
class ReportGenerator:
    """Reporting and Data Visualization (Only Invoice generation function remains)."""
    def __init__(self, db):
        self.db = db
        logging.info("Reporting Module loaded.")

    def generate_invoice_pdf(self, sale_id):
        sale = self.db.session.query(SaleTransaction).filter_by(id=sale_id).first()
        if not sale or not sale.product:
            messagebox.showerror("Error", "Sales record or product not found for invoice generation.")
            return

        customer_name = sale.customer.name if sale.customer else 'Retail Customer'
        
        pdf_path = os.path.join(INVOICE_DIR, f"Invoice_{sale_id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf")
        
        # PDF Canvas Setup
        c = canvas.Canvas(pdf_path, pagesize=A4)
        width, height = A4
        margin = 50
        
        # FONT Setup
        c.setFont(PDF_FONT, 24); c.setFillColor(colors.HexColor(THEME["primary"])); c.drawString(margin, height - margin, "ENTERPRISE ERP SYSTEM")
        c.setFont(PDF_FONT, 12); c.drawString(margin, height - margin - 20, "Address: Turkey / Istanbul")

        c.setFont(PDF_FONT + '-Bold', 14); c.setFillColor(colors.black)
        c.drawString(width - 250, height - margin - 20, f"INVOICE NO: {sale_id:05d}")
        c.drawString(width - 250, height - margin - 40, f"Customer: {customer_name}")
        c.drawString(width - 250, height - margin - 60, f"Date: {sale.date.strftime('%d.%m.%Y')}")
        
        y_start = height - 170
        c.setFont(PDF_FONT + '-Bold', 12)
        c.drawString(margin, y_start, "Product"); c.drawString(width/2 - 50, y_start, "Qty"); c.drawString(width/2 + 50, y_start, "Unit Price"); c.drawString(width - 100, y_start, "Total")
        c.line(margin - 10, y_start - 5, width - margin + 10, y_start - 5)
        
        y_line = y_start - 25
        ara_toplam = sale.revenue
        kdv_orani = 0.20
        kdv = ara_toplam * kdv_orani
        genel_toplam = ara_toplam + kdv
        
        c.setFont(PDF_FONT, 12)
        c.drawString(margin, y_line, sale.product.name)
        c.drawString(width/2 - 50, y_line, str(sale.qty))
        c.drawString(width/2 + 50, y_line, f"{sale.unit_price:,.2f} $")
        c.drawString(width - 100, y_line, f"{ara_toplam:,.2f} $")
        
        y_total = y_line - 100
        c.line(width - 250, y_total + 10, width - margin + 10, y_total + 10)
        c.setFont(PDF_FONT, 12)
        c.drawString(width - 200, y_total, "Subtotal:")
        c.drawString(width - 100, y_total, f"{ara_toplam:,.2f} $")
        y_total -= 20
        c.drawString(width - 200, y_total, f"VAT (%{kdv_orani*100:.0f}):")
        c.drawString(width - 100, y_total, f"{kdv:,.2f} $")
        y_total -= 30
        c.setFont(PDF_FONT + '-Bold', 14)
        c.drawString(width - 200, y_total, "TOTAL:")
        c.drawString(width - 100, y_total, f"{genel_toplam:,.2f} $")
        
        # Footer
        c.setFont(PDF_FONT, 9); c.setFillColor(colors.HexColor(THEME["text_dark"]))
        c.drawString(margin, margin, "This document was automatically generated by ERP system. No signature required.")
        
        c.save()
        webbrowser.open(pdf_path)
        logging.info(f"Invoice PDF created: {pdf_path}")
        messagebox.showinfo("Successful", f"Invoice created successfully and opened:\n{pdf_path}")
    
# =============================================================================
# 5. MAIN APPLICATION (MainApp)
# =============================================================================

class MainApp:
    def __init__(self, root):
        self.root = root
        
        # Load Language and Theme Settings
        self.config = load_config()
        self.lang_code = self.config.get("lang", "en")
        self.L = self._load_lang()
        self.apply_theme() 
        
        # Core Infrastructure Objects
        self.db_manager = DatabaseManager()
        self.auth_manager = AuthManager(self.db_manager)
        
        # Module Managers
        self.system_manager = SystemManager(self.db_manager) 
        self.inventory_module = InventoryManager(self.db_manager)
        self.sales_module = SalesManager(self.db_manager, self.inventory_module) 
        self.finance_module = FinanceManager(self.db_manager)
        self.crm_module = CrmManager(self.db_manager)
        self.hr_module = HrManager(self.db_manager)
        self.report_module = ReportGenerator(self.db_manager) # Only invoice generation remains

        # UI Setup
        self.setup_window()
        self.login_screen()
        
        self.start_system_tasks()
        
    def _load_lang(self):
        """Language Dictionary (English, Turkish, and German)."""
        # --- German Dictionary ---
        if self.lang_code == 'de':
            return {
                "app_title": "Ultimatives Integriertes ERP System v12.3", "menu_home": "HAUPTBILDSCHIRM", 
                "menu_sales": "VERKAUFSVORGÄNGE", "menu_inventory": "LAGER & INVENTAR", 
                "menu_finance": "FINANZMANAGEMENT", "menu_crm": "KUNDENBEZIEHUNGEN", 
                "menu_hr": "PERSONALWESEN",
                "menu_settings": "SYSTEMEINSTELLUNGEN", "menu_usermgmt": "BENUTZERVERWALTUNG", 
                "btn_logout": "ABMELDEN", # Çeviri Eklendi
                
                "kpi_rev": "Gesamtumsatz (Gesamt)", "kpi_prof": "Nettogewinn (Gesamt)", 
                "kpi_stock": "Aktive Produkte", "kpi_user": "Aktive Benutzer", 
                
                "lbl_login": "PERSONAL-ANMELDUNG", "lbl_employee_id": "Mitarbeiter-Nr", 
                "lbl_password": "Passwort", "btn_login": "ANMELDEN", 
                "msg_login_fail": "Mitarbeiter-Nr oder Passwort falsch.",
                
                "lbl_prod_name": "Produktname", "lbl_sku": "SKU-Code", 
                "lbl_cost": "Einstandspreis (TL)", "lbl_price": "Verkaufspreis (TL)",
                "lbl_stock": "Lagerbestand", "btn_save": "PRODUKT SPEICHERN",
                
                "col_id": "ID", "col_name": "Name", "col_stock": "Lagerbestand", "col_price": "Preis", 
                "col_cost": "Kosten", "lbl_date": "Verkaufsdatum", "lbl_qty": "Verkaufsmenge",
                "lbl_customer": "Kunde Auswählen", "btn_new_sale": "VERKAUF ERFASSEN", 
                "btn_invoice": "RECHNUNG ERSTELLEN", "btn_add_customer": "NEUEN KUNDEN HINZUFÜGEN", 
                "lbl_cust_email": "E-Mail", "lbl_cust_phone": "Telefon", "lbl_contact_person": "Ansprechpartner",
                
                "lbl_username": "Benutzername (Name)", "lbl_empid": "Mitarbeiter-Nr (Login)",
                "lbl_role": "Berechtigungsrolle", "lbl_rank": "Berechtigungsstufe", 
                "btn_register_user": "BENUTZER REGISTRIEREN",
                
                "lbl_rec_type": "Aufzeichnungsart", "lbl_amount": "Betrag (TL)",
                "lbl_category": "Kategorie", "lbl_desc": "Beschreibung",
                "btn_add_record": "AUFZEICHNUNG HINZUFÜGEN", "col_type": "Art", "col_amount": "Betrag",
                
                "home_sales_list": "Alle Verkäufe",
                
                "set_lang": "Sprachauswahl", "set_theme": "Themenauswahl", 
                "set_backup": "Datenbanksicherung & Wiederherstellung", "btn_backup": "JETZT SICHERN",
                "btn_restore": "VON SICHERUNG WIEDERHERSTELLEN", "btn_apply": "EINSTELLUNGEN ANWENDEN"
            }
        
        # --- English Dictionary ---
        if self.lang_code == 'en':
            return {
                "app_title": "Ultimate Integrated ERP System v12.3", "menu_home": "HOME SCREEN", 
                "menu_sales": "SALES OPERATIONS", "menu_inventory": "STOCK & INVENTORY", 
                "menu_finance": "FINANCE MANAGEMENT", "menu_crm": "CUSTOMER RELATIONS", 
                "menu_hr": "HUMAN RESOURCES",
                "menu_settings": "SYSTEM SETTINGS", "menu_usermgmt": "USER MANAGEMENT", 
                "btn_logout": "LOGOUT",
                
                "kpi_rev": "Total Revenue (All Time)", "kpi_prof": "Net Profit (All Time)", 
                "kpi_stock": "Active Products", "kpi_user": "Active Users", 
                
                "lbl_login": "PERSONNEL LOGIN", "lbl_employee_id": "Employee No", 
                "lbl_password": "Password", "btn_login": "LOGIN", 
                "msg_login_fail": "Employee No or password incorrect.",
                
                "lbl_prod_name": "Product Name", "lbl_sku": "SKU Code", 
                "lbl_cost": "Unit Cost ($)", "lbl_price": "Unit Selling Price ($)",
                "lbl_stock": "Stock Quantity", "btn_save": "SAVE PRODUCT",
                
                "col_id": "ID", "col_name": "Name", "col_stock": "Stock Qty", "col_price": "Price", 
                "col_cost": "Cost", "lbl_date": "Sale Date", "lbl_qty": "Sale Quantity",
                "lbl_customer": "Select Customer", "btn_new_sale": "RECORD SALE", 
                "btn_invoice": "GENERATE INVOICE", "btn_add_customer": "ADD NEW CUSTOMER", 
                "lbl_cust_email": "Email", "lbl_cust_phone": "Phone", "lbl_contact_person": "Contact Person",
                
                "lbl_username": "Username (Name)", "lbl_empid": "Employee No (Login)",
                "lbl_role": "Authority Role", "lbl_rank": "Authority Rank", 
                "btn_register_user": "REGISTER USER",
                
                "lbl_rec_type": "Record Type", "lbl_amount": "Amount ($)",
                "lbl_category": "Category", "lbl_desc": "Description",
                "btn_add_record": "ADD RECORD", "col_type": "Type", "col_amount": "Amount",
                
                "home_sales_list": "All Sales Transactions",
                
                "set_lang": "Language Selection", "set_theme": "Theme Selection", 
                "set_backup": "Database Backup & Restore", "btn_backup": "CREATE BACKUP NOW",
                "btn_restore": "RELOAD FROM BACKUP", "btn_apply": "APPLY SETTINGS"
            }
            
        # --- Turkish (Default) Dictionary ---
        return {
            "app_title": "Ultimate Entegre ERP Sistemi v12.3", "menu_home": "ANA EKRAN", 
            "menu_sales": "SATIŞ OPERASYONLARI", "menu_inventory": "STOK VE ENVANTER", 
            "menu_finance": "FİNANS YÖNETİMİ", "menu_crm": "MÜŞTERİ İLİŞKİLERİ", 
            "menu_hr": "İNSAN KAYNAKLARI",
            "menu_settings": "SİSTEM AYARLARI", "menu_usermgmt": "KULLANICI YÖNETİMİ", 
            "btn_logout": "ÇIKIŞ YAP", # Çeviri Key'i eklendi
            
            "kpi_rev": "Toplam Ciro (Tüm Zaman)", "kpi_prof": "Net Kâr (Tüm Zaman)", 
            "kpi_stock": "Aktif Ürün Sayısı", "kpi_user": "Aktif Kullanıcı", 
            
            "lbl_login": "PERSONEL GİRİŞİ", "lbl_employee_id": "Çalışan No", 
            "lbl_password": "Şifre", "btn_login": "GİRİŞ YAP", 
            "msg_login_fail": "Çalışan No veya şifre hatalı.",
            
            "lbl_prod_name": "Ürün Adı", "lbl_sku": "SKU Kodu", 
            "lbl_cost": "Birim Maliyet (TL)", "lbl_price": "Birim Satış Fiyatı (TL)",
            "lbl_stock": "Stok Adedi", "btn_save": "ÜRÜNÜ KAYDET",
            
            "col_id": "ID", "col_name": "Adı", "col_stock": "Stok Adedi", "col_price": "Fiyat", 
            "col_cost": "Maliyet", "lbl_date": "Satış Tarihi", "lbl_qty": "Satış Adedi",
            "lbl_customer": "Müşteri Seçin", "btn_new_sale": "SATIŞI KAYDET", 
            "btn_invoice": "FATURA OLUŞTUR", "btn_add_customer": "YENİ MÜŞTERİ EKLE", 
            "lbl_cust_email": "E-posta", "lbl_cust_phone": "Telefon", "lbl_contact_person": "Yetkili Kişi",
            
            "lbl_username": "Kullanıcı Adı (İsim)", "lbl_empid": "Çalışan No (Giriş)",
            "lbl_role": "Yetki Rolü", "lbl_rank": "Yetki Seviyesi (Rank)", 
            "btn_register_user": "KULLANICIYI KAYDET",
            
            "lbl_rec_type": "Kayıt Tipi", "lbl_amount": "Tutar (TL)",
            "lbl_category": "Kategori", "lbl_desc": "Açıklama",
            "btn_add_record": "KAYIT EKLE", "col_type": "Tip", "col_amount": "Tutar",
            
            "home_sales_list": "Tüm Yapılan Satışlar",
            
            "set_lang": "Dil Seçimi", "set_theme": "Tema Seçimi", 
            "set_backup": "Veritabanı Yedekleme ve Geri Yükleme", "btn_backup": "ŞİMDİ YEDEK AL",
            "btn_restore": "YEDEKTEN GERİ YÜKLE", "btn_apply": "AYARLARI UYGULA"
        }
        
    def apply_theme(self):
        """Apply selected theme to UI elements."""
        global THEME
        THEME = THEMES[CURRENT_THEME_NAME]
        
        style = ttk.Style()
        style.theme_use('clam')
        style.configure('TFrame', background=THEME["bg_light"])
        style.configure('Accent.TButton', background=THEME["accent"], foreground='white', font=('Arial', 10, 'bold'))
        style.map('Accent.TButton', background=[('active', THEME["success"])])
        
        if hasattr(self, 'root'):
            self.root.configure(bg=THEME["bg_light"])

    def setup_window(self):
        self.root.title(self.L["app_title"])
        self.root.state('zoomed')
        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)
        self.apply_theme()
        
    def on_closing(self):
        if messagebox.askokcancel("Exit", "Are you sure you want to exit the application?"):
            self.db_manager.session.close()
            self.root.destroy()
            
    def login_screen(self):
        self.clear_main_frame()
        login_frame = tk.Frame(self.root, bg=THEME["bg_light"], padx=50, pady=50)
        login_frame.place(relx=0.5, rely=0.5, anchor=tk.CENTER)
        
        tk.Label(login_frame, text=self.L["lbl_login"], bg=THEME["bg_light"], fg=THEME["primary"], font=("Arial", 16, "bold")).pack(pady=20)
        tk.Label(login_frame, text=self.L["lbl_employee_id"], bg=THEME["bg_light"]).pack(pady=(10, 0)) 
        self.login_employee_id = ttk.Entry(login_frame, width=30, font=("Arial", 12)); self.login_employee_id.pack(pady=5)
        tk.Label(login_frame, text=self.L["lbl_password"], bg=THEME["bg_light"]).pack(pady=(10, 0))
        self.login_password = ttk.Entry(login_frame, show="*", width=30, font=("Arial", 12)); self.login_password.pack(pady=5)
        self.login_password.bind('<Return>', lambda event: self.handle_login())

        ttk.Button(login_frame, text=self.L["btn_login"], command=self.handle_login, style='Accent.TButton').pack(pady=20)
        self.login_employee_id.insert(0, '99999'); self.login_password.insert(0, '123456')

    def handle_login(self):
        if self.auth_manager.login(self.login_employee_id.get(), self.login_password.get()):
            messagebox.showinfo("Successful", f"Welcome, {self.auth_manager.current_user.username} (Rank: {self.auth_manager.current_user.rank})!")
            self.main_dashboard()
        else:
            messagebox.showerror("Error", self.L["msg_login_fail"])
            
    def clear_main_frame(self):
        for widget in self.root.winfo_children(): widget.destroy()

    def main_dashboard(self):
        self.clear_main_frame()
        self.create_sidebar()
        self.content_frame = tk.Frame(self.root, bg=THEME["bg_light"])
        self.content_frame.pack(side="right", fill="both", expand=True, padx=20, pady=20)
        self.show_home_screen()

    def create_sidebar(self):
        self.sidebar = tk.Frame(self.root, bg=THEME["secondary"], width=300); self.sidebar.pack(side="left", fill="y"); self.sidebar.pack_propagate(False)
        tk.Label(self.sidebar, text=self.L["app_title"].split(" ")[0], bg=THEME["secondary"], fg=THEME["accent"], font=("Arial", 20, "bold")).pack(pady=(20, 10))
        
        # Rank: 5=Admin, 4=Finance, 3=Inventory, 2=Sales_Manager, 1=Sales_Staff
        menu_items = [
            ("menu_home", self.show_home_screen, 1),
            ("menu_sales", self.show_sales_module, 1),
            ("menu_inventory", self.show_inventory_module, ROLE_RANKS['Inventory']),
            ("menu_crm", self.show_crm_module, ROLE_RANKS['Sales_Manager']),
            ("menu_finance", self.show_finance_module, ROLE_RANKS['Finance']),
            # Raporlama modülü kullanıcı isteği üzerine kaldırıldı.
            ("menu_usermgmt", self.show_user_management_module, ROLE_RANKS['Admin']),
            ("menu_settings", self.show_settings_module, ROLE_RANKS['Admin']) 
        ]
        
        for text_key, command, required_rank in menu_items:
            if not self.auth_manager.has_permission(required_rank): continue

            tk.Button(self.sidebar, text=self.L[text_key], command=command, bg=THEME["primary"], fg=THEME["white"], font=("Arial", 12), relief="flat", pady=10, width=25).pack(pady=2, padx=10, fill="x")

        # LOGOUT Button with language variable
        tk.Button(self.sidebar, text=self.L["btn_logout"], command=lambda: self.auth_manager.logout() or self.login_screen(), bg=THEME["danger"], fg=THEME["white"], font=("Arial", 12, "bold"), relief="flat", pady=10, width=25).pack(pady=(50, 10), padx=10, fill="x")
        
        self.time_label = tk.Label(self.sidebar, text="", bg=THEME["secondary"], fg=THEME["accent"], font=("Arial", 10, "bold"))
        self.time_label.pack(side="bottom", pady=10)

    def start_system_tasks(self):
        schedule.every(1).minutes.do(lambda: logging.info("Scheduled task running."))
        schedule.every().day.at("02:00").do(lambda: self.system_manager.create_manual_backup()) 
        self.run_scheduled_tasks()
        self.update_time()

    def run_scheduled_tasks(self):
        try:
            schedule.run_pending()
        except Exception as e:
            logging.error(f"Scheduled task error: {e}")
        self.root.after(60000, self.run_scheduled_tasks)
        
    def update_time(self):
        if hasattr(self, 'time_label') and self.time_label.winfo_exists():
            self.time_label.config(text=f"System Time: {datetime.now().strftime('%d-%m-%Y %H:%M:%S')}")
            self.sidebar.config(bg=THEME["secondary"])
            self.time_label.config(bg=THEME["secondary"], fg=THEME["accent"])
        
        self.root.after(1000, self.update_time)

    def clear_content_frame(self):
        if hasattr(self, 'content_frame'):
            for widget in self.content_frame.winfo_children(): widget.destroy()

    def _create_kpi_card(self, parent, title, value, color):
        card = tk.Frame(parent, bg=THEME["white"], padx=20, pady=15, highlightbackground=color, highlightthickness=2)
        card.pack(side="left", fill="x", expand=True, padx=10)
        tk.Label(card, text=title, bg=THEME["white"], fg="#7f8c8d", font=("Arial", 10)).pack(anchor="w")
        tk.Label(card, text=value, bg=THEME["white"], fg=color, font=("Arial", 22, "bold")).pack(anchor="w")


    # --- 5.1. HOME SCREEN MODULE (UPDATED) ---
    def show_home_screen(self):
        self.clear_content_frame()
        tk.Label(self.content_frame, text=self.L["menu_home"], font=("Arial", 24, "bold"), bg=THEME["bg_light"], fg=THEME["primary"]).pack(pady=10, anchor="w")
        
        # 1. KPI Cards
        kpi_frame = tk.Frame(self.content_frame, bg=THEME["bg_light"]); kpi_frame.pack(fill="x", pady=20)
        self._create_kpi_card(kpi_frame, self.L["kpi_rev"], f"{self.finance_module.calculate_revenue():,.2f} TL", THEME["success"])
        self._create_kpi_card(kpi_frame, self.L["kpi_prof"], f"{self.finance_module.calculate_profit():,.2f} TL", THEME["accent"])
        self._create_kpi_card(kpi_frame, self.L["kpi_stock"], self.db_manager.session.query(Product).count(), THEME["warning"])
        self._create_kpi_card(kpi_frame, self.L["kpi_user"], self.hr_module.get_user_count(), THEME["primary"])

        # 2. Sales List (added in place of reporting)
        tk.Label(self.content_frame, text=self.L["home_sales_list"], font=("Arial", 16, "bold"), bg=THEME["bg_light"], fg=THEME["primary"]).pack(pady=(30, 10), anchor="w")
        
        list_frame = tk.Frame(self.content_frame, bg=THEME["white"], padx=10, pady=10)
        list_frame.pack(fill="both", expand=True)

        cols = ("ID", "Date", "Product", "Qty", "Revenue", "Customer")
        self.home_sales_tree = ttk.Treeview(list_frame, columns=cols, show="headings")
        self.home_sales_tree.column("ID", width=40, anchor="center")
        headers = [self.L["col_id"], "Date", "Product", self.L["lbl_qty"], "Revenue", "Customer"]
        for i, col in enumerate(cols): 
            self.home_sales_tree.heading(col, text=headers[i]); self.home_sales_tree.column(col, width=120)
        
        self.home_sales_tree.pack(fill="both", expand=True)
        self.refresh_home_sales_table()
        
    def refresh_home_sales_table(self):
        if not hasattr(self, 'home_sales_tree') or not self.home_sales_tree.winfo_exists(): return
        for item in self.home_sales_tree.get_children(): self.home_sales_tree.delete(item)
        
        for sale in self.db_manager.get_sales_transactions():
            customer_name = sale.customer.name if sale.customer else 'Perakende'
            self.home_sales_tree.insert("", tk.END, values=(
                sale.id, 
                sale.date.strftime('%Y-%m-%d'), 
                sale.product.name, 
                sale.qty, 
                f"{sale.revenue:,.2f}", 
                customer_name
            ))

    # --- 5.2. ENVANTER MODÜLÜ (AKTİF) ---
    def show_inventory_module(self):
        if not self.auth_manager.has_permission(ROLE_RANKS['Inventory']):
            self.show_permission_denied("Stok yönetimi için yetkiniz Rank 3 veya üzeri olmalıdır.")
            return
            
        self.clear_content_frame()
        tk.Label(self.content_frame, text=self.L["menu_inventory"], font=("Arial", 24, "bold"), bg=THEME["bg_light"], fg=THEME["primary"]).pack(pady=10, anchor="w")
        
        main_paned = ttk.Panedwindow(self.content_frame, orient=tk.HORIZONTAL)
        main_paned.pack(fill="both", expand=True)

        left_frame = ttk.Frame(main_paned, width=350); main_paned.add(left_frame)
        tk.Label(left_frame, text="PRODUCT CARD", font=("Arial", 14, "bold"), bg=THEME["bg_light"]).pack(pady=10)

        entries = {}; labels = [("lbl_prod_name", "name"), ("lbl_sku", "sku"), ("lbl_cost", "cost"), ("lbl_price", "price"), ("lbl_stock", "stock")]
        for lbl_key, key in labels:
            tk.Label(left_frame, text=self.L[lbl_key], bg=THEME["bg_light"], anchor="w").pack(fill="x", padx=10, pady=(5,0))
            ent = ttk.Entry(left_frame); ent.pack(fill="x", padx=10, pady=2); entries[key] = ent

        def save_product():
            success, msg = self.inventory_module.create_product(entries["name"].get(), entries["sku"].get(), entries["cost"].get(), entries["price"].get(), entries["stock"].get())
            if success: 
                messagebox.showinfo("Successful", msg)
                for entry in entries.values(): entry.delete(0, tk.END)
                self.refresh_inventory_table()
            else: 
                messagebox.showerror("Error", msg)

        tk.Button(left_frame, text=self.L["btn_save"], command=save_product, bg=THEME["success"], fg="white", relief="flat", pady=8).pack(fill="x", padx=10, pady=20)
        
        right_frame = ttk.Frame(main_paned); main_paned.add(right_frame)
        cols = ("ID", "Name", "SKU", "Cost", "Price", "Stock")
        self.inventory_tree = ttk.Treeview(right_frame, columns=cols, show="headings")
        self.inventory_tree.column("ID", width=40, anchor="center")
        headers = [self.L["col_id"], self.L["col_name"], "SKU", self.L["col_cost"], self.L["col_price"], self.L["col_stock"]]
        for i, col in enumerate(cols): 
            self.inventory_tree.heading(col, text=headers[i]); self.inventory_tree.column(col, width=120)
        
        self.inventory_tree.pack(fill="both", expand=True)
        self.refresh_inventory_table()
        
    def refresh_inventory_table(self):
        if not hasattr(self, 'inventory_tree') or not self.inventory_tree.winfo_exists(): return
        for item in self.inventory_tree.get_children(): self.inventory_tree.delete(item)
        for product in self.db_manager.get_all_products():
            self.inventory_tree.insert("", tk.END, values=(product.id, product.name, product.sku, f"{product.cost:,.2f}", f"{product.price:,.2f}", product.stock_qty))
        
        # Main screen's sales list refresh call
        self.refresh_home_sales_table() 

    # --- 5.3. SALES MODULE (ACTIVE - WITH INVOICE BUTTON CONTROL) ---
    def show_sales_module(self):
        if not self.auth_manager.has_permission(ROLE_RANKS['Sales_Staff']):
            self.show_permission_denied("You must have sales permission to use sales operations.")
            return

        self.clear_content_frame()
        tk.Label(self.content_frame, text=self.L["menu_sales"], font=("Arial", 24, "bold"), bg=THEME["bg_light"], fg=THEME["primary"]).pack(pady=10, anchor="w")

        main_paned = ttk.Panedwindow(self.content_frame, orient=tk.HORIZONTAL)
        main_paned.pack(fill="both", expand=True)

        # 1. Left Panel: New Sale Entry
        left_frame = ttk.Frame(main_paned, width=350); main_paned.add(left_frame)
        tk.Label(left_frame, text="NEW SALE RECORD", font=("Arial", 14, "bold"), bg=THEME["bg_light"]).pack(pady=10)
        
        tk.Label(left_frame, text="Select Product", bg=THEME["bg_light"], anchor="w").pack(fill="x", padx=10, pady=(5,0))
        self.product_var = tk.StringVar(left_frame)
        self.product_options = {p.name: p.id for p in self.db_manager.get_all_products()}
        product_names = list(self.product_options.keys())
        if not product_names: product_names = ["-- No Products --"]
        
        self.product_combo = ttk.Combobox(left_frame, textvariable=self.product_var, values=product_names, state='readonly')
        self.product_combo.pack(fill="x", padx=10, pady=2)
        if product_names and product_names[0] != "-- No Products --": self.product_combo.set(product_names[0])
        self.product_combo.bind("<<ComboboxSelected>>", self.update_sale_product_details)

        tk.Label(left_frame, text=self.L["lbl_customer"], bg=THEME["bg_light"], anchor="w").pack(fill="x", padx=10, pady=(5,0))
        self.customer_var = tk.StringVar(left_frame)
        self.customer_options = {c.name: c.id for c in self.db_manager.get_all_customers()}
        customer_names = ["-- Retail Customer --"] + list(self.customer_options.keys())
        self.customer_combo = ttk.Combobox(left_frame, textvariable=self.customer_var, values=customer_names, state='readonly')
        self.customer_combo.pack(fill="x", padx=10, pady=2); self.customer_combo.set(customer_names[0])
        
        tk.Label(left_frame, text=self.L["lbl_qty"], bg=THEME["bg_light"], anchor="w").pack(fill="x", padx=10, pady=(5,0))
        self.qty_entry = ttk.Entry(left_frame); self.qty_entry.pack(fill="x", padx=10, pady=2)
        
        self.detail_frame = tk.Frame(left_frame, bg=THEME["white"], padx=10, pady=10); self.detail_frame.pack(fill="x", padx=10, pady=10)
        self.stock_lbl = tk.Label(self.detail_frame, text="Stock: 0", bg=THEME["white"], anchor="w", fg=THEME["danger"]); self.stock_lbl.pack(fill="x")
        self.price_lbl = tk.Label(self.detail_frame, text="Price: 0.00 $", bg=THEME["white"], anchor="w"); self.price_lbl.pack(fill="x")
        self.update_sale_product_details(None)
        
        def process_sale():
            product_name = self.product_var.get()
            qty = self.qty_entry.get()
            customer_name = self.customer_var.get()
            
            product_id = self.product_options.get(product_name)
            customer_id = self.customer_options.get(customer_name)
            
            if product_id is None:
                messagebox.showerror("Error", "Please select a valid product.")
                return

            success, msg = self.sales_module.record_sale(product_id, qty, customer_id)
            
            if success:
                messagebox.showinfo("Successful", msg)
                self.qty_entry.delete(0, tk.END)
                self.refresh_sales_table()
                self.refresh_inventory_table() 
                self.update_sale_product_details(None) 
            else:
                messagebox.showerror("Error", msg)

        tk.Button(left_frame, text=self.L["btn_new_sale"], command=process_sale, bg=THEME["accent"], fg="white", relief="flat", pady=8).pack(fill="x", padx=10, pady=20)


        # 2. Right Panel: Sales Transaction List
        right_frame = ttk.Frame(main_paned); main_paned.add(right_frame)
        cols = ("ID", "Date", "Product", "Qty", "Price", "Revenue", "Profit", "Customer")
        self.sales_tree = ttk.Treeview(right_frame, columns=cols, show="headings")
        self.sales_tree.column("ID", width=40, anchor="center")
        headers = [self.L["col_id"], "Date", "Product", self.L["lbl_qty"], "Unit Price", "Revenue", "Profit", "Customer"]
        for i, col in enumerate(cols): 
            self.sales_tree.heading(col, text=headers[i]); self.sales_tree.column(col, width=100)
        
        self.sales_tree.pack(fill="both", expand=True)
        self.refresh_sales_table()

        # Invoice Button
        self.invoice_btn = tk.Button(right_frame, text=self.L["btn_invoice"], command=self.generate_invoice_from_selection, bg=THEME["primary"], fg="white", relief="flat", pady=5)
        self.invoice_btn.pack(pady=5, anchor="e", padx=5)
        
        # Event to control invoice button clickability
        self.sales_tree.bind('<<TreeviewSelect>>', self._check_invoice_button_state)
        self.invoice_btn.config(state=tk.DISABLED) # Initially inactive

    def _check_invoice_button_state(self, event=None):
        """Enable Invoice button if a selection is in Treeview."""
        selected_item = self.sales_tree.focus()
        if selected_item:
            self.invoice_btn.config(state=tk.NORMAL)
        else:
            self.invoice_btn.config(state=tk.DISABLED)

    def update_sale_product_details(self, event):
        """Update selected product's stock and price information."""
        product_name = self.product_var.get()
        product = self.db_manager.get_product_by_name(product_name)
        
        if product:
            self.stock_lbl.config(text=f"Stock: {product.stock_qty}", fg=THEME["danger"] if product.stock_qty < 10 else THEME["success"])
            self.price_lbl.config(text=f"Price: {product.price:,.2f} $")
        else:
            self.stock_lbl.config(text="Stock: 0", fg=THEME["danger"])
            self.price_lbl.config(text="Price: 0.00 $")

    def refresh_sales_table(self):
        if not hasattr(self, 'sales_tree') or not self.sales_tree.winfo_exists(): return
        for item in self.sales_tree.get_children(): self.sales_tree.delete(item)
        
        for sale in self.db_manager.get_sales_transactions():
            customer_name = sale.customer.name if sale.customer else 'Retail'
            self.sales_tree.insert("", tk.END, values=(
                sale.id, 
                sale.date.strftime('%Y-%m-%d'), 
                sale.product.name, 
                sale.qty, 
                f"{sale.unit_price:,.2f}", 
                f"{sale.revenue:,.2f}", 
                f"{sale.profit:,.2f}",
                customer_name
            ))
        self._check_invoice_button_state() 
        self.refresh_home_sales_table() # Also update sales list on main screen

    def generate_invoice_from_selection(self):
        selected_item = self.sales_tree.focus()
        if not selected_item:
            messagebox.showwarning("Warning", "Please select a sales transaction from the list.")
            return

        values = self.sales_tree.item(selected_item, 'values')
        sale_id = int(values[0]) 
        
        self.report_module.generate_invoice_pdf(sale_id)


    # --- 5.4. CRM MODÜLÜ (AKTİF) ---
    def show_crm_module(self):
        if not self.auth_manager.has_permission(ROLE_RANKS['Sales_Manager']):
            self.show_permission_denied("Müşteri yönetimi için yetkiniz Rank 2 veya üzeri olmalıdır.")
            return

        self.clear_content_frame()
        tk.Label(self.content_frame, text=self.L["menu_crm"], font=("Arial", 24, "bold"), bg=THEME["bg_light"], fg=THEME["primary"]).pack(pady=10, anchor="w")

        main_paned = ttk.Panedwindow(self.content_frame, orient=tk.HORIZONTAL)
        main_paned.pack(fill="both", expand=True)

        left_frame = ttk.Frame(main_paned, width=350); main_paned.add(left_frame)
        tk.Label(left_frame, text="NEW CUSTOMER RECORD", font=("Arial", 14, "bold"), bg=THEME["bg_light"]).pack(pady=10)

        cust_entries = {}; cust_labels = [("col_name", "name"), ("lbl_contact_person", "contact"), ("lbl_cust_email", "email"), ("lbl_cust_phone", "phone")]
        for lbl_key, key in cust_labels:
            tk.Label(left_frame, text=self.L[lbl_key], bg=THEME["bg_light"], anchor="w").pack(fill="x", padx=10, pady=(5,0))
            ent = ttk.Entry(left_frame); ent.pack(fill="x", padx=10, pady=2); cust_entries[key] = ent

        def save_customer():
            success, msg = self.crm_module.create_customer(
                cust_entries["name"].get(), cust_entries["email"].get(), 
                cust_entries["phone"].get(), cust_entries["contact"].get()
            )
            if success: 
                messagebox.showinfo("Successful", msg)
                for entry in cust_entries.values(): entry.delete(0, tk.END)
                self.refresh_customer_table()
                self.update_customer_combobox() 
            else: 
                messagebox.showerror("Error", msg)

        tk.Button(left_frame, text=self.L["btn_register_user"].replace("USER", "CUSTOMER"), command=save_customer, bg=THEME["success"], fg="white", relief="flat", pady=8).pack(fill="x", padx=10, pady=20)

        right_frame = ttk.Frame(main_paned); main_paned.add(right_frame)
        cols = ("ID", "Name", "ContactPerson", "Email", "Phone")
        self.customer_tree = ttk.Treeview(right_frame, columns=cols, show="headings")
        self.customer_tree.column("ID", width=40, anchor="center")
        headers = [self.L["col_id"], self.L["col_name"], self.L["lbl_contact_person"], self.L["lbl_cust_email"], self.L["lbl_cust_phone"]]
        for i, col in enumerate(cols): 
            self.customer_tree.heading(col, text=headers[i]); self.customer_tree.column(col, width=150)
        
        self.customer_tree.pack(fill="both", expand=True)
        self.refresh_customer_table()

    def refresh_customer_table(self):
        if not hasattr(self, 'customer_tree') or not self.customer_tree.winfo_exists(): return
        for item in self.customer_tree.get_children(): self.customer_tree.delete(item)
        for customer in self.db_manager.get_all_customers():
            self.customer_tree.insert("", tk.END, values=(
                customer.id, customer.name, customer.contact_person, customer.email, customer.phone
            ))
            
    def update_customer_combobox(self):
        """Satış modülündeki müşteri Combobox'unu günceller."""
        if hasattr(self, 'customer_combo') and self.customer_combo.winfo_exists():
            self.customer_options = {c.name: c.id for c in self.db_manager.get_all_customers()}
            customer_names = ["-- Retail Customer --"] + list(self.customer_options.keys())
            self.customer_combo['values'] = customer_names
            self.customer_combo.set(customer_names[0])


    # --- 5.5. FİNANS MODÜLÜ (AKTİF) ---
    def show_finance_module(self):
        if not self.auth_manager.has_permission(ROLE_RANKS['Finance']):
            self.show_permission_denied("Finans yönetimi için yetkiniz Rank 4 veya üzeri olmalıdır.")
            return
            
        self.clear_content_frame()
        tk.Label(self.content_frame, text=self.L["menu_finance"], font=("Arial", 24, "bold"), bg=THEME["bg_light"], fg=THEME["primary"]).pack(pady=10, anchor="w")

        main_paned = ttk.Panedwindow(self.content_frame, orient=tk.HORIZONTAL)
        main_paned.pack(fill="both", expand=True)

        left_frame = ttk.Frame(main_paned, width=350); main_paned.add(left_frame)
        tk.Label(left_frame, text="NEW FINANCIAL RECORD", font=("Arial", 14, "bold"), bg=THEME["bg_light"]).pack(pady=10)

        tk.Label(left_frame, text=self.L["lbl_rec_type"], bg=THEME["bg_light"], anchor="w").pack(fill="x", padx=10, pady=(5,0))
        self.record_type_var = tk.StringVar(left_frame)
        ttk.Combobox(left_frame, textvariable=self.record_type_var, values=['INCOME', 'EXPENSE'], state='readonly').pack(fill="x", padx=10, pady=2)
        self.record_type_var.set('EXPENSE')

        tk.Label(left_frame, text=self.L["lbl_amount"], bg=THEME["bg_light"], anchor="w").pack(fill="x", padx=10, pady=(5,0))
        self.amount_entry = ttk.Entry(left_frame); self.amount_entry.pack(fill="x", padx=10, pady=2)

        tk.Label(left_frame, text=self.L["lbl_category"], bg=THEME["bg_light"], anchor="w").pack(fill="x", padx=10, pady=(5,0))
        categories = ['Salary', 'Rent', 'Invoice', 'Office Supplies', 'Investment', 'Sales Income', 'Other Income', 'Other Expense']
        self.category_var = tk.StringVar(left_frame)
        ttk.Combobox(left_frame, textvariable=self.category_var, values=categories).pack(fill="x", padx=10, pady=2)
        self.category_var.set('Salary')

        tk.Label(left_frame, text=self.L["lbl_desc"], bg=THEME["bg_light"], anchor="w").pack(fill="x", padx=10, pady=(5,0))
        self.desc_text = tk.Text(left_frame, height=5, width=40); self.desc_text.pack(fill="x", padx=10, pady=2)

        def add_record():
            success, msg = self.finance_module.add_finance_record(
                self.record_type_var.get(), self.amount_entry.get(), 
                self.category_var.get(), self.desc_text.get("1.0", tk.END).strip()
            )
            if success: 
                messagebox.showinfo("Successful", msg)
                self.amount_entry.delete(0, tk.END)
                self.desc_text.delete("1.0", tk.END)
                self.refresh_finance_table()
            else: 
                messagebox.showerror("Error", msg)

        tk.Button(left_frame, text=self.L["btn_add_record"], command=add_record, bg=THEME["accent"], fg="white", relief="flat", pady=8).pack(fill="x", padx=10, pady=20)


        right_frame = ttk.Frame(main_paned); main_paned.add(right_frame)
        cols = ("ID", "Date", "Type", "Category", "Amount", "Description")
        self.finance_tree = ttk.Treeview(right_frame, columns=cols, show="headings")
        self.finance_tree.column("ID", width=40, anchor="center")
        headers = [self.L["col_id"], "Date", self.L["col_type"], self.L["lbl_category"], self.L["col_amount"], self.L["lbl_desc"]]
        for i, col in enumerate(cols): 
            self.finance_tree.heading(col, text=headers[i]); self.finance_tree.column(col, width=100)
        
        self.finance_tree.column("Description", width=250)
        self.finance_tree.pack(fill="both", expand=True)
        self.refresh_finance_table()

    def refresh_finance_table(self):
        if not hasattr(self, 'finance_tree') or not self.finance_tree.winfo_exists(): return
        for item in self.finance_tree.get_children(): self.finance_tree.delete(item)
        for record in self.db_manager.get_financial_records():
            tag = 'income' if record.type == 'INCOME' else 'expense'
            self.finance_tree.tag_configure('income', background='#e8f6f3', foreground=THEME["success"]) 
            self.finance_tree.tag_configure('expense', background='#fdedec', foreground=THEME["danger"]) 
            
            self.finance_tree.insert("", tk.END, values=(
                record.id, record.date.strftime('%Y-%m-%d'), record.type, 
                record.category, f"{record.amount:,.2f}", record.description
            ), tags=(tag,))
        
        # Financial data changed, update main screen KPIs
        self.main_dashboard()


    # --- 5.6. RAPOR MODÜLÜ KALDIRILDI ---
    # Kullanıcı isteği üzerine 'show_report_module' fonksiyonu kaldırılmıştır.


    # --- 5.7. İK MODÜLÜ (PLACEHOLDER) ---
    def show_hr_module(self):
        if not self.auth_manager.has_permission(ROLE_RANKS['Finance']):
            self.show_permission_denied("İnsan Kaynakları yönetimi için yetkiniz Rank 4 veya üzeri olmalıdır.")
            return
            
        self.clear_content_frame()
        tk.Label(self.content_frame, text=self.L["menu_hr"], font=("Arial", 24, "bold"), bg=THEME["bg_light"], fg=THEME["primary"]).pack(pady=10, anchor="w")
        tk.Label(self.content_frame, text="İNSAN KAYNAKLARI MODÜLÜ: Çalışanların Performans ve İzinleri Buradan Yönetilecektir.", bg=THEME["bg_light"], fg=THEME["danger"]).pack(pady=50)
        
    # --- 5.8. KULLANICI YÖNETİMİ MODÜLÜ (AKTİF) ---
    def show_user_management_module(self):
        if not self.auth_manager.has_permission(ROLE_RANKS['Admin']):
            self.show_permission_denied("User management requires Admin access (Rank 5).")
            return
            
        self.clear_content_frame()
        tk.Label(self.content_frame, text=self.L["menu_usermgmt"], font=("Arial", 24, "bold"), bg=THEME["bg_light"], fg=THEME["primary"]).pack(pady=10, anchor="w")

        main_paned = ttk.Panedwindow(self.content_frame, orient=tk.HORIZONTAL)
        main_paned.pack(fill="both", expand=True)

        left_frame = ttk.Frame(main_paned, width=350); main_paned.add(left_frame)
        tk.Label(left_frame, text="YENİ KULLANICI / YETKİLENDİRME", font=("Arial", 14, "bold"), bg=THEME["bg_light"]).pack(pady=10)

        user_entries = {}; user_labels = [("lbl_username", "username"), ("lbl_empid", "employee_id"), ("lbl_password", "password")]
        for lbl_key, key in user_labels:
            tk.Label(left_frame, text=self.L[lbl_key], bg=THEME["bg_light"], anchor="w").pack(fill="x", padx=10, pady=(5,0))
            ent = ttk.Entry(left_frame, show="*" if key == "password" else ""); ent.pack(fill="x", padx=10, pady=2); user_entries[key] = ent
        
        tk.Label(left_frame, text=self.L["lbl_role"], bg=THEME["bg_light"], anchor="w").pack(fill="x", padx=10, pady=(5,0))
        self.role_var = tk.StringVar(left_frame)
        roles = list(ROLE_RANKS.keys())
        ttk.Combobox(left_frame, textvariable=self.role_var, values=roles, state='readonly').pack(fill="x", padx=10, pady=2)
        self.role_var.set('Sales_Staff')
        
        def register_user():
            success, msg = self.hr_module.register_new_user(
                user_entries["username"].get(), user_entries["employee_id"].get(), 
                user_entries["password"].get(), self.role_var.get()
            )
            if success:
                messagebox.showinfo("Successful", msg)
                for entry in user_entries.values(): entry.delete(0, tk.END)
                self.refresh_user_table()
            else:
                messagebox.showerror("Error", msg)

        tk.Button(left_frame, text=self.L["btn_register_user"], command=register_user, bg=THEME["accent"], fg="white", relief="flat", pady=8).pack(fill="x", padx=10, pady=20)


        right_frame = ttk.Frame(main_paned); main_paned.add(right_frame)
        cols = ("ID", "Username", "EmployeeID", "Role", "Rank", "Active", "LastLogin")
        self.user_tree = ttk.Treeview(right_frame, columns=cols, show="headings")
        self.user_tree.column("ID", width=40, anchor="center")
        headers = [self.L["col_id"], self.L["lbl_username"], self.L["lbl_empid"], self.L["lbl_role"], "Rank", "Aktif?", "Son Giriş"]
        for i, col in enumerate(cols): 
            self.user_tree.heading(col, text=headers[i]); self.user_tree.column(col, width=100)
        
        self.user_tree.column("LastLogin", width=120)
        self.user_tree.pack(fill="both", expand=True)
        self.refresh_user_table()

    def refresh_user_table(self):
        if not hasattr(self, 'user_tree') or not self.user_tree.winfo_exists(): return
        for item in self.user_tree.get_children(): self.user_tree.delete(item)
        for user in self.db_manager.get_all_users():
            last_login_str = user.last_login.strftime('%Y-%m-%d %H:%M') if user.last_login else 'Yok'
            self.user_tree.insert("", tk.END, values=(
                user.id, user.username, user.employee_id, user.role, user.rank, 
                "✅" if user.is_active else "❌", last_login_str
            ))
            
    # --- 5.9. SİSTEM AYARLARI MODÜLÜ (AKTİF) ---
    def show_settings_module(self):
        if not self.auth_manager.has_permission(ROLE_RANKS['Admin']):
            self.show_permission_denied("System settings access requires Admin access (Rank 5).")
            return
            
        self.clear_content_frame()
        tk.Label(self.content_frame, text=self.L["menu_settings"], font=("Arial", 24, "bold"), bg=THEME["bg_light"], fg=THEME["primary"]).pack(pady=10, anchor="w")

        settings_frame = tk.Frame(self.content_frame, bg=THEME["white"], padx=20, pady=20, highlightbackground=THEME["primary"], highlightthickness=1); 
        settings_frame.pack(fill="x", padx=50, pady=20)

        # Dil Ayarı
        tk.Label(settings_frame, text=self.L["set_lang"], font=("Arial", 14, "bold"), bg=THEME["white"]).pack(pady=(10, 5), anchor="w")
        self.lang_var = tk.StringVar(settings_frame, value=self.config.get("lang", "tr"))
        ttk.Combobox(settings_frame, textvariable=self.lang_var, values=['tr', 'en', 'de'], state='readonly', width=20).pack(pady=5, anchor="w")
        tk.Label(settings_frame, text="* Dil ayarının geçerli olması için uygulamayı yeniden başlatmanız gerekmektedir.", bg=THEME["white"], fg=THEME["danger"]).pack(pady=(0, 10), anchor="w")

        # Tema Ayarı
        tk.Label(settings_frame, text=self.L["set_theme"], font=("Arial", 14, "bold"), bg=THEME["white"]).pack(pady=(10, 5), anchor="w")
        self.theme_var = tk.StringVar(settings_frame, value=CURRENT_THEME_NAME)
        ttk.Combobox(settings_frame, textvariable=self.theme_var, values=list(THEMES.keys()), state='readonly', width=20).pack(pady=5, anchor="w")

        # Ayarları Uygula Butonu
        tk.Button(settings_frame, text=self.L["btn_apply"], command=self._apply_settings, bg=THEME["accent"], fg="white", relief="flat", pady=8).pack(pady=20, anchor="w")

        # Yedekleme / Geri Yükleme
        backup_frame = tk.Frame(self.content_frame, bg=THEME["white"], padx=20, pady=20, highlightbackground=THEME["warning"], highlightthickness=1); 
        backup_frame.pack(fill="x", padx=50, pady=20)
        tk.Label(backup_frame, text=self.L["set_backup"], font=("Arial", 14, "bold"), bg=THEME["white"]).pack(pady=(10, 5), anchor="w")
        
        tk.Button(backup_frame, text=self.L["btn_backup"], command=self.system_manager.create_manual_backup, bg=THEME["success"], fg="white", relief="flat", pady=8).pack(side="left", padx=10, pady=10)
        tk.Button(backup_frame, text=self.L["btn_restore"], command=self._handle_restore_backup, bg=THEME["danger"], fg="white", relief="flat", pady=8).pack(side="left", padx=10, pady=10)

    def _apply_settings(self):
        """Dil ve Tema ayarlarını kaydeder ve günceller."""
        global CURRENT_THEME_NAME, THEME
        
        new_lang = self.lang_var.get()
        new_theme = self.theme_var.get()
        
        if new_theme != CURRENT_THEME_NAME:
            CURRENT_THEME_NAME = new_theme
            self.apply_theme()
            self.main_dashboard() 

        self.config["lang"] = new_lang
        self.config["theme"] = new_theme
        if save_config(self.config):
            messagebox.showinfo("Settings Applied", "Theme updated successfully.")
            if new_lang != self.lang_code:
                 messagebox.showwarning("Restart Required", "Restart the application for language settings to take full effect.")
        else:
            messagebox.showerror("Error", "Settings could not be saved to file.")

    def _handle_restore_backup(self):
        """Geri yükleme işlemini başlatır ve başarılı olursa yeniden başlatmayı yönetir."""
        success, msg = self.system_manager.restore_backup()
        if success:
            self.db_manager.session.close()
            self.root.destroy()
            
    # --- YETKİ REDDEDİLDİ EKRANI ---
    def show_permission_denied(self, message):
        self.clear_content_frame()
        tk.Label(self.content_frame, text="⛔ ERİŞİM ENGELLENDİ", font=("Arial", 24, "bold"), bg=THEME["bg_light"], fg=THEME["danger"]).pack(pady=50, anchor="center")
        tk.Label(self.content_frame, text=message, font=("Arial", 14), bg=THEME["bg_light"], fg=THEME["text_dark"]).pack(pady=20, anchor="center")


# =============================================================================
# 6. UYGULAMA BAŞLANGICI
# =============================================================================

if __name__ == '__main__':
    initial_config = load_config()
    lang_code = initial_config.get('lang', 'en')

    try:
        if lang_code == 'tr':
            locale.setlocale(locale.LC_ALL, 'tr_TR.UTF-8')
        elif lang_code == 'en':
            locale.setlocale(locale.LC_ALL, 'en_US.UTF-8')
        elif lang_code == 'de':
            locale.setlocale(locale.LC_ALL, 'de_DE.UTF-8')
        else:
            locale.setlocale(locale.LC_ALL, '') 
    except locale.Error:
        logging.warning("Locale settings could not be applied.")

    root = tk.Tk()
    app = MainApp(root)
    root.mainloop()