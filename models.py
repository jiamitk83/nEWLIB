from extensions import db
from datetime import datetime

class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    custom_id = db.Column(db.String(20), unique=True, nullable=False)
    name = db.Column(db.String(100), nullable=False)
    role = db.Column(db.String(10), nullable=False)
    class_name = db.Column(db.String(20))
    department = db.Column(db.String(50))
    
    transactions = db.relationship('Transaction', backref='user', lazy=True)

class Book(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    author = db.Column(db.String(100), nullable=False)
    isbn = db.Column(db.String(20), unique=True)
    category = db.Column(db.String(50), nullable=False)
    quantity = db.Column(db.Integer, nullable=False)
    available_qty = db.Column(db.Integer, nullable=False)
    
    transactions = db.relationship('Transaction', backref='book', lazy=True)

class Transaction(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    book_id = db.Column(db.Integer, db.ForeignKey('book.id'), nullable=False)
    issue_date = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    due_date = db.Column(db.DateTime, nullable=False)
    return_date = db.Column(db.DateTime)
    fine_amount = db.Column(db.Float, default=0.0)
    status = db.Column(db.String(10), default='issued')

    @property
    def is_overdue(self):
        if self.return_date:
            return False
        return datetime.utcnow() > self.due_date

    def calculate_fine(self):
        if self.return_date:
            overdue_days = (self.return_date - self.due_date).days
        else:
            overdue_days = (datetime.utcnow() - self.due_date).days
        return max(0, overdue_days) * 10

