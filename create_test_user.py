from app import create_app, db
from app.models import User
from werkzeug.security import generate_password_hash

app = create_app()

with app.app_context():
    # Clear existing users
    User.query.delete()
    
    # Create test user
    user = User(
        email="test@example.com",
        pin_hash=generate_password_hash("1234"),
        recovery_code="123456"
    )
    
    db.session.add(user)
    db.session.commit()
    print("✅ Test user created successfully!")
    print("📧 Email: test@example.com")
    print("🔑 PIN: 1234")
    print("🔐 Recovery Code: 123456")
    print("\n🌐 Go to: http://localhost:5001/login")
