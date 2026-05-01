from datetime import datetime
import re

def generate_custom_id(role):
    from app import db
    from models import User
    from sqlalchemy import func
    year = datetime.now().year
    prefix = 'STU' if role == 'student' else 'TCH'
    pattern = f'{prefix}-{year}-\\d{{3}}'
    
    max_id = db.session.query(func.max(User.custom_id)).filter(
        User.custom_id.op('regexp')(pattern.replace('\\d', '[0-9]'))
    ).scalar()
    
    if max_id:
        num = int(re.search(r'-(\\d{{3}})$', max_id).group(1)) + 1
    else:
        num = 1
    
    return f'{prefix}-{year}-{num:03d}'

def calculate_due_date(role):
    from datetime import timedelta
    issue_date = datetime.utcnow()
    days = 7 if role == 'student' else 30
    return issue_date + timedelta(days=days)

def is_book_available(book_id):
    from app import db
    from models import Book
    book = Book.query.get(book_id)
    return book and book.available_qty > 0

def can_user_borrow(user_id, book_id):
    from app import db
    from models import User, Transaction
    user = User.query.get(user_id)
    book_id_int = int(book_id)
    issued_count = Transaction.query.filter_by(user_id=user_id, status='issued').count()
    if issued_count >= (3 if user.role == 'student' else 5):
        return False
    existing = Transaction.query.filter_by(user_id=user_id, book_id=book_id_int, status='issued').first()
    return not existing

FINE_RATE_PER_DAY = 10.0

