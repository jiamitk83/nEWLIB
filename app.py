from flask import Flask, render_template, redirect, url_for, flash, request, send_file
from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate
from flask_wtf import FlaskForm
from wtforms import StringField, IntegerField, SelectField, SubmitField
from wtforms.validators import DataRequired, Length, NumberRange
from config import Config
from datetime import datetime
import io
import csv
from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
import os

app = Flask(__name__)
app.config['SECRET_KEY'] = 'library-erp-secret-key'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///library.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

from extensions import db, migrate
db.init_app(app)
migrate.init_app(app)

from models import User, Book, Transaction
from utils import generate_custom_id, calculate_due_date, is_book_available, can_user_borrow

class UserForm(FlaskForm):
    name = StringField('Name', validators=[DataRequired(), Length(min=2, max=100)])
    role = SelectField('Role', choices=[('student', 'Student'), ('teacher', 'Teacher')], validators=[DataRequired()])
    class_name = StringField('Class/Section')
    department = StringField('Department')
    submit = SubmitField('Save')

class BookForm(FlaskForm):
    title = StringField('Title', validators=[DataRequired(), Length(max=200)])
    author = StringField('Author', validators=[DataRequired(), Length(max=100)])
    isbn = StringField('ISBN')
    category = StringField('Category', validators=[DataRequired(), Length(max=50)])
    quantity = IntegerField('Total Quantity', validators=[DataRequired(), NumberRange(min=1)])
    available_qty = IntegerField('Available Quantity', validators=[DataRequired(), NumberRange(min=0)])
    submit = SubmitField('Save')

def generate_custom_id(role):
    year = datetime.now().year
    prefix = 'STU' if role == 'student' else 'TCH'
    last_id = db.session.query(db.func.max(User.custom_id)).filter(
        User.custom_id.like(f'{prefix}-{year}%')
    ).scalar()
    if last_id:
        num = int(last_id[-3:]) + 1
    else:
        num = 1
    return f'{prefix}-{year}-{num:03d}'

def calculate_due_date(role):
    from datetime import timedelta
    issue_date = datetime.utcnow()
    days = 7 if role == 'student' else 30
    return issue_date + timedelta(days=days)

def is_book_available(book_id):
    book = Book.query.get(book_id)
    return book and book.available_qty > 0

def can_user_borrow(user_id, book_id):
    user = User.query.get(user_id)
    issued_count = Transaction.query.filter_by(user_id=user_id, status='issued').count()
    if issued_count >= (3 if user.role == 'student' else 5):
        return False
    existing = Transaction.query.filter_by(user_id=user_id, book_id=book_id, status='issued').first()
    return not existing

@app.route('/')
def dashboard():
    total_users = User.query.count()
    total_books = Book.query.count()
    total_issued = Transaction.query.filter_by(status='issued').count()
    overdue = Transaction.query.filter(Transaction.due_date < datetime.utcnow(), Transaction.return_date.is_(None)).count()
    users = User.query.limit(5).all()
    transactions = Transaction.query.order_by(Transaction.issue_date.desc()).limit(5).all()
    return render_template('dashboard.html', total_users=total_users, total_books=total_books, total_issued=total_issued, overdue=overdue, users=users, transactions=transactions)

@app.route('/users')
def users():
    users = User.query.all()
    return render_template('users.html', users=users)

@app.route('/add_user', methods=['GET', 'POST'])
def add_user():
    form = UserForm()
    if form.validate_on_submit():
        custom_id = generate_custom_id(form.role.data)
        user = User(custom_id=custom_id, name=form.name.data, role=form.role.data, class_name=form.class_name.data, department=form.department.data)
        db.session.add(user)
        db.session.commit()
        flash('User created!')
        return redirect(url_for('users'))
    return render_template('add_user.html', form=form)

@app.route('/delete_user/<int:user_id>')
def delete_user(user_id):
    user = User.query.get_or_404(user_id)
    db.session.delete(user)
    db.session.commit()
    flash('User deleted!')
    return redirect(url_for('users'))

@app.route('/books')
def books():
    books = Book.query.all()
    return render_template('books.html', books=books)

@app.route('/add_book', methods=['GET', 'POST'])
def add_book():
    form = BookForm()
    if form.validate_on_submit():
        book = Book(title=form.title.data, author=form.author.data, isbn=form.isbn.data or None, category=form.category.data, quantity=form.quantity.data, available_qty=form.available_qty.data)
        db.session.add(book)
        db.session.commit()
        flash('Book added!')
        return redirect(url_for('books'))
    return render_template('add_book.html', form=form)

@app.route('/delete_book/<int:book_id>')
def delete_book(book_id):
    book = Book.query.get_or_404(book_id)
    db.session.delete(book)
    db.session.commit()
    flash('Book deleted!')
    return redirect(url_for('books'))

@app.route('/issue', methods=['GET', 'POST'])
def issue_book():
    if request.method == 'POST':
        user_id = int(request.form['user_id'])
        book_id = int(request.form['book_id'])
        if not can_user_borrow(user_id, book_id) or not is_book_available(book_id):
            flash('Cannot issue book!')
            return redirect(url_for('issue'))
        user = User.query.get(user_id)
        book = Book.query.get(book_id)
        due = calculate_due_date(user.role)
        trans = Transaction(user_id=user_id, book_id=book_id, due_date=due)
        book.available_qty -= 1
        db.session.add(trans)
        db.session.commit()
        flash('Book issued!')
        return redirect(url_for('dashboard'))
    users = User.query.all()
    books = Book.query.filter(Book.available_qty > 0).all()
    return render_template('issue.html', users=users, books=books)

@app.route('/issued')
def issued():
    transactions = Transaction.query.filter_by(status='issued').all()
    return render_template('issued.html', transactions=transactions)

@app.route('/return/<int:trans_id>', methods=['POST'])
def return_book(trans_id):
    trans = Transaction.query.get_or_404(trans_id)
    trans.return_date = datetime.utcnow()
    trans.fine_amount = trans.calculate_fine()
    trans.status = 'returned'
    trans.book.available_qty += 1
    db.session.commit()
    flash(f'Book returned! Fine: ${trans.fine_amount}')
    return redirect(url_for('issued'))

@app.route('/reports/issued')
def report_issued():
    trans = Transaction.query.all()
    return generate_report(trans, 'Issued Books')

@app.route('/reports/overdue')
def report_overdue():
    overdue = Transaction.query.filter(Transaction.due_date < datetime.utcnow(), Transaction.return_date.is_(None)).all()
    return generate_report(overdue, 'Overdue Books')

def generate_report(transactions, title):
    fmt = request.args.get('format', 'html')
    if fmt == 'pdf':
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=letter)
        styles = getSampleStyleSheet()
        data = [['User', 'Book', 'Issue', 'Due', 'Status', 'Fine']]
        for t in transactions:
            data.append([t.user.custom_id, t.book.title[:20], t.issue_date.strftime('%Y-%m-%d'), t.due_date.strftime('%Y-%m-%d'), t.status.upper(), f'${t.fine_amount or 0}'])
        table = Table(data)
        table.setStyle(TableStyle([('BACKGROUND', (0, 0), (-1, 0), colors.grey), ('ALIGN', (0, 0), (-1, -1), 'CENTER')]))
        story = [Paragraph(title, styles['Title']), table]
        doc.build(story)
        buffer.seek(0)
        return send_file(buffer, download_name=f'{title}.pdf', as_attachment=True)
    return render_template('reports.html', transactions=transactions, title=title)

@app.errorhandler(404)
def not_found(e):
    return 'Not Found', 404

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
    app.run(debug=True)
