from flask import Flask, request, jsonify, abort
from flask_sqlalchemy import SQLAlchemy
from marshmallow import Schema, fields, ValidationError, validates
from sqlalchemy import func
from datetime import datetime

app = Flask(__name__)
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///ecommerce.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
db = SQLAlchemy(app)


class Category(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False, unique=True)
    products = db.relationship('Product', back_populates='category', cascade='all, delete-orphan')


class Product(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    price = db.Column(db.Float, nullable=False)
    stock = db.Column(db.Integer, nullable=False, default=0)
    category_id = db.Column(db.Integer, db.ForeignKey('category.id'), nullable=False)
    category = db.relationship('Category', back_populates='products')


class Client(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(120), nullable=False, unique=True)
    orders = db.relationship('Order', back_populates='client', cascade='all, delete-orphan')


class Order(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    client_id = db.Column(db.Integer, db.ForeignKey('client.id'), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    items = db.relationship('OrderItem', back_populates='order', cascade='all, delete-orphan')
    client = db.relationship('Client', back_populates='orders')


class OrderItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey('order.id'), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey('product.id'), nullable=False)
    quantity = db.Column(db.Integer, nullable=False)
    order = db.relationship('Order', back_populates='items')
    product = db.relationship('Product')


class CategorySchema(Schema):
    id = fields.Int(dump_only=True)
    name = fields.Str(required=True)
    products = fields.List(fields.Nested(lambda: ProductSchema(exclude=('category',))), dump_only=True)


class ProductSchema(Schema):
    id = fields.Int(dump_only=True)
    name = fields.Str(required=True)
    price = fields.Float(required=True)
    stock = fields.Int(required=True)
    category_id = fields.Int(required=True)

    @validates("stock")
    def validate_stock(self, v):
        if v < 0:
            raise ValidationError("Stock cannot be negative")


class ClientSchema(Schema):
    id = fields.Int(dump_only=True)
    name = fields.Str(required=True)
    email = fields.Email(required=True)


class OrderItemSchema(Schema):
    id = fields.Int(dump_only=True)
    product_id = fields.Int(required=True)
    quantity = fields.Int(required=True)
    product = fields.Nested(ProductSchema, dump_only=True)


class OrderSchema(Schema):
    id = fields.Int(dump_only=True)
    client_id = fields.Int(required=True)
    created_at = fields.DateTime(dump_only=True)
    items = fields.List(fields.Nested(OrderItemSchema), dump_only=True)


category_schema = CategorySchema()
categories_schema = CategorySchema(many=True)
product_schema = ProductSchema()
products_schema = ProductSchema(many=True)
client_schema = ClientSchema()
clients_schema = ClientSchema(many=True)
order_schema = OrderSchema()
orders_schema = OrderSchema(many=True)


with app.app_context():
    db.create_all()



def paginate(query, default_page=1, default_size=5):
    page = max(int(request.args.get('page', default_page) or default_page), 1)
    size = min(max(int(request.args.get('size', default_size) or default_size), 1), 100)
    items = query.paginate(page=page, per_page=size, error_out=False)
    return {
        "count": items.total,
        "pages": items.pages,
        "page": page,
        "results": [i for i in items.items]
    }


@app.post("/api/categories/")
def create_category():
    data = request.get_json(force=True, silent=True) or {}
    loaded = category_schema.load(data)
    category = Category(**loaded)
    db.session.add(category)
    db.session.commit()
    return category_schema.dump(category), 201


@app.get("/api/categories/")
def list_categories():
    q = request.args.get('q', '').strip().lower()
    query = Category.query
    if q:
        query = query.filter(func.lower(Category.name).contains(q))
    data = paginate(query)
    data["results"] = categories_schema.dump(data["results"])
    return jsonify(data)


@app.put("/api/categories/<int:category_id>")
@app.patch("/api/categories/<int:category_id>")
def update_category(category_id):
    category = Category.query.get_or_404(category_id)
    data = request.get_json(force=True, silent=True) or {}
    loaded = category_schema.load(data, partial=True)
    for k, v in loaded.items():
        setattr(category, k, v)
    db.session.commit()
    return category_schema.dump(category)


@app.delete("/api/categories/<int:category_id>")
def delete_category(category_id):
    category = Category.query.get_or_404(category_id)
    db.session.delete(category)
    db.session.commit()
    return "", 204



@app.post("/api/products/")
def create_product():
    data = request.get_json(force=True, silent=True) or {}
    loaded = product_schema.load(data)
    if not Category.query.get(loaded.get("category_id")):
        abort(400, description="Category not found")
    product = Product(**loaded)
    db.session.add(product)
    db.session.commit()
    return product_schema.dump(product), 201


@app.get("/api/products/")
def list_products():
    q = request.args.get('q', '').strip().lower()
    category_id = request.args.get('category_id', '')
    query = Product.query
    if category_id:
        query = query.filter(Product.category_id == category_id)
    if q:
        query = query.filter(func.lower(Product.name).contains(q))
    data = paginate(query)
    data["results"] = products_schema.dump(data["results"])
    return jsonify(data)


@app.put("/api/products/<int:product_id>")
@app.patch("/api/products/<int:product_id>")
def update_product(product_id):
    product = Product.query.get_or_404(product_id)
    data = request.get_json(force=True, silent=True) or {}
    loaded = product_schema.load(data, partial=True)
    if "category_id" in loaded and not Category.query.get(loaded.get("category_id")):
        abort(400, description="Category not found")
    for k, v in loaded.items():
        setattr(product, k, v)
    db.session.commit()
    return product_schema.dump(product)


@app.delete("/api/products/<int:product_id>")
def delete_product(product_id):
    product = Product.query.get_or_404(product_id)
    db.session.delete(product)
    db.session.commit()
    return "", 204



@app.post("/api/clients/")
def create_client():
    data = request.get_json(force=True, silent=True) or {}
    loaded = client_schema.load(data)
    client = Client(**loaded)
    db.session.add(client)
    db.session.commit()
    return client_schema.dump(client), 201


@app.get("/api/clients/")
def list_clients():
    data = paginate(Client.query)
    data["results"] = clients_schema.dump(data["results"])
    return jsonify(data)



@app.post("/api/orders/")
def create_order():
    data = request.get_json(force=True, silent=True) or {}
    client_id = data.get("client_id")
    items = data.get("items", [])
    client = Client.query.get(client_id)
    if not client:
        abort(400, description="Client not found")
    order = Order(client_id=client_id)
    db.session.add(order)
    db.session.flush()
    for i in items:
        product = Product.query.get(i["product_id"])
        if not product or product.stock < i["quantity"]:
            abort(400, description=f"Invalid product or insufficient stock for {i.get('product_id')}")
        product.stock -= i["quantity"]
        order_item = OrderItem(order_id=order.id, product_id=product.id, quantity=i["quantity"])
        db.session.add(order_item)
    db.session.commit()
    return order_schema.dump(order), 201


@app.get("/api/orders/")
def list_orders():
    data = paginate(Order.query)
    data["results"] = orders_schema.dump(data["results"])
    return jsonify(data)


if __name__ == '__main__':
    app.run(debug=True)
