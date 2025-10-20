from flask import Flask, render_template, request, redirect, url_for, flash, session, jsonify
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps
import os
from datetime import datetime

# --- App setup ---
app = Flask(__name__, instance_relative_config=True)
app.config.from_mapping(
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-secret-key"),
    SQLALCHEMY_DATABASE_URI = "sqlite:///" + os.path.join(app.instance_path, "dishcovery.sqlite"),
    SQLALCHEMY_TRACK_MODIFICATIONS = False
)

# ensure instance folder exists
os.makedirs(app.instance_path, exist_ok=True)

db = SQLAlchemy(app)

# --- Models ---
class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

class Order(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    total = db.Column(db.Float, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    items = db.relationship("OrderItem", backref="order", cascade="all, delete-orphan")

class OrderItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey("order.id"), nullable=False)
    dish = db.Column(db.String(200), nullable=False)
    price = db.Column(db.Float, nullable=False)
    quantity = db.Column(db.Integer, nullable=False)

# --- Helpers ---
def login_required(f):
    @wraps(f)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return wrapped

# --- Routes ---
@app.route("/")
def index():
    if "user_id" in session:
        return redirect(url_for("home"))
    return redirect(url_for("login"))

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        user = User.query.filter_by(username=username).first()
        if user and user.check_password(password):
            session.clear()
            session["user_id"] = user.id
            session["username"] = user.username
            flash("Logged in successfully.", "success")
            return redirect(url_for("home"))
        flash("Invalid username or password.", "danger")
    return render_template("login.html")

@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("login"))

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        if not username or not password:
            flash("Please provide username and password.", "warning")
        elif User.query.filter_by(username=username).first():
            flash("Username already exists.", "warning")
        else:
            user = User(username=username)
            user.set_password(password)
            db.session.add(user)
            db.session.commit()
            flash("Account created. Please login.", "success")
            return redirect(url_for("login"))
    return render_template("register.html")

@app.route("/home")
@login_required
def home():
    return render_template("home.html", username=session.get("username"))

@app.route("/about")
@login_required
def about():
    return render_template("aboutus.html", username=session.get("username"))

@app.route("/explore")
@login_required
def explore():
    return render_template("exploredish.html", username=session.get("username"))

@app.route("/order")
@login_required
def order_page():
    return render_template("order.html", username=session.get("username"))

@app.route("/checkout", methods=["POST"])
@login_required
def checkout():
    """
    Expects JSON payload:
    { "cart": [{ "dish": "...", "price": 150, "quantity": 2 }, ...] }
    """
    data = request.get_json()
    if not data or "cart" not in data:
        return jsonify({"ok": False, "message": "No cart received"}), 400

    cart = data["cart"]
    if not isinstance(cart, list) or len(cart) == 0:
        return jsonify({"ok": False, "message": "Cart is empty"}), 400

    try:
        total = 0.0
        for it in cart:
            total += float(it.get("price", 0)) * int(it.get("quantity", 0))
        # create order
        order = Order(user_id=session["user_id"], total=total)
        db.session.add(order)
        db.session.flush()  # get order.id
        for it in cart:
            dish = str(it.get("dish", ""))
            price = float(it.get("price", 0))
            qty = int(it.get("quantity", 0))
            if qty <= 0:
                continue
            oi = OrderItem(order_id=order.id, dish=dish, price=price, quantity=qty)
            db.session.add(oi)
        db.session.commit()
        return jsonify({"ok": True, "message": "Order placed", "order_id": order.id})
    except Exception as e:
        db.session.rollback()
        return jsonify({"ok": False, "message": "Server error: " + str(e)}), 500

# CLI helper
@app.cli.command("init-db")
def init_db():
    db.create_all()
    print("Initialized the database.")

if __name__ == "__main__":
    with app.app_context():
        db.create_all()
    app.run(debug=True)
