from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate
from config import Config

db = SQLAlchemy()
migrate = None

def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)

    global db, migrate
    db.init_app(app)
    migrate = Migrate(app, db)

    # Register blueprints or routes
    from app import bp as main_bp
    app.register_blueprint(main_bp)

    # Create tables
    with app.app_context():
        db.create_all()

    return app

