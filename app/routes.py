from flask import Blueprint, render_template, request, redirect, url_for, flash, session, jsonify
from werkzeug.security import generate_password_hash, check_password_hash
import secrets
from app import db, mail
from app.models import User, Note
from flask_mail import Message
from datetime import datetime

bp = Blueprint('main', __name__)

# Helper functions
def send_email(subject, recipient, body):
    msg = Message(subject, recipients=[recipient])
    msg.body = body
    mail.send(msg)

# Routes
@bp.route('/')
def index():
    if 'user_id' in session:
        return redirect(url_for('main.dashboard'))
    return render_template('index.html')

@bp.route('/setup', methods=['GET', 'POST'])
def setup():
    """First-time setup - create user with PIN"""
    if User.query.first():
        flash('System already set up! Please login.', 'info')
        return redirect(url_for('main.login'))
    
    if request.method == 'POST':
        email = request.form.get('email')
        pin = request.form.get('pin')
        pin_confirm = request.form.get('pin_confirm')
        
        if not email or not pin:
            flash('Email and PIN are required', 'danger')
            return redirect(url_for('main.setup'))
        
        if pin != pin_confirm:
            flash('PINs do not match', 'danger')
            return redirect(url_for('main.setup'))
        
        if len(pin) < 4:
            flash('PIN must be at least 4 digits', 'danger')
            return redirect(url_for('main.setup'))
        
        # Create user
        user = User(
            email=email,
            pin_hash=generate_password_hash(pin),
            recovery_code=secrets.randbelow(900000) + 100000  # 6-digit code
        )
        db.session.add(user)
        db.session.commit()
        
        # Send recovery code via email
        send_email(
            'Your LifeBalance Recovery Code',
            email,
            f'Your recovery code is: {user.recovery_code}\n\nKeep this safe!'
        )
        
        flash('Account created! Check your email for recovery code.', 'success')
        return redirect(url_for('main.login'))
    
    return render_template('setup.html')

@bp.route('/login', methods=['GET', 'POST'])
def login():
    if 'user_id' in session:
        return redirect(url_for('main.dashboard'))
    
    if request.method == 'POST':
        email = request.form.get('email')
        pin = request.form.get('pin')
        
        user = User.query.filter_by(email=email).first()
        
        if user and user.is_active and check_password_hash(user.pin_hash, pin):
            session['user_id'] = user.id
            session['email'] = user.email
            flash('Login successful!', 'success')
            
            # Send login notification email
            send_email(
                'Login Notification - LifeBalance Notes',
                user.email,
                f'New login detected at {datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")}'
            )
            
            return redirect(url_for('main.dashboard'))
        else:
            flash('Invalid email or PIN', 'danger')
    
    return render_template('login.html')

@bp.route('/recover', methods=['GET', 'POST'])
def recover():
    if request.method == 'POST':
        email = request.form.get('email')
        recovery_code = request.form.get('recovery_code')
        new_pin = request.form.get('new_pin')
        
        user = User.query.filter_by(email=email).first()
        
        if user and str(user.recovery_code) == recovery_code:
            # Update PIN
            user.pin_hash = generate_password_hash(new_pin)
            # Generate new recovery code
            user.recovery_code = secrets.randbelow(900000) + 100000
            db.session.commit()
            
            # Send email with new recovery code
            send_email(
                'PIN Reset Successful',
                user.email,
                f'Your PIN has been reset.\nNew recovery code: {user.recovery_code}'
            )
            
            flash('PIN reset successful! Check email for new recovery code.', 'success')
            return redirect(url_for('main.login'))
        else:
            flash('Invalid email or recovery code', 'danger')
    
    return render_template('recover.html')

@bp.route('/logout')
def logout():
    session.clear()
    flash('Logged out successfully', 'info')
    return redirect(url_for('main.index'))

@bp.route('/dashboard')
def dashboard():
    if 'user_id' not in session:
        return redirect(url_for('main.login'))
    
    user_id = session['user_id']
    notes = Note.query.filter_by(user_id=user_id).order_by(Note.updated_at.desc()).all()
    
    stats = {
        'total': len(notes),
        'completed': len([n for n in notes if n.progress == 100]),
        'in_progress': len([n for n in notes if 0 < n.progress < 100]),
    }
    
    return render_template('dashboard.html', notes=notes, stats=stats)

@bp.route('/notes/create', methods=['GET', 'POST'])
def create_note():
    if 'user_id' not in session:
        return redirect(url_for('main.login'))
    
    if request.method == 'POST':
        title = request.form.get('title')
        content = request.form.get('content')
        category = request.form.get('category', 'General')
        tags = request.form.get('tags', '')
        progress = int(request.form.get('progress', 0))
        priority = int(request.form.get('priority', 1))
        
        note = Note(
            title=title,
            content=content,
            category=category,
            tags=tags,
            progress=progress,
            priority=priority,
            user_id=session['user_id']
        )
        
        db.session.add(note)
        db.session.commit()
        
        # Send email notification
        send_email(
            'New Note Created - LifeBalance',
            session['email'],
            f'You created a new note: {title}\nCategory: {category}\nProgress: {progress}%'
        )
        
        flash('Note created successfully!', 'success')
        return redirect(url_for('main.dashboard'))
    
    return render_template('create_note.html')

@bp.route('/notes/<int:note_id>/edit', methods=['GET', 'POST'])
def edit_note(note_id):
    if 'user_id' not in session:
        return redirect(url_for('main.login'))
    
    note = Note.query.get_or_404(note_id)
    
    # Check ownership
    if note.user_id != session['user_id']:
        flash('Access denied', 'danger')
        return redirect(url_for('main.dashboard'))
    
    if request.method == 'POST':
        note.title = request.form.get('title')
        note.content = request.form.get('content')
        note.category = request.form.get('category', 'General')
        note.tags = request.form.get('tags', '')
        note.progress = int(request.form.get('progress', 0))
        note.priority = int(request.form.get('priority', 1))
        note.updated_at = datetime.utcnow()
        
        db.session.commit()
        
        # Send update notification
        send_email(
            'Note Updated - LifeBalance',
            session['email'],
            f'You updated note: {note.title}\nProgress: {note.progress}%'
        )
        
        flash('Note updated successfully!', 'success')
        return redirect(url_for('main.dashboard'))
    
    return render_template('edit_note.html', note=note)

@bp.route('/notes/<int:note_id>/delete', methods=['POST'])
def delete_note(note_id):
    if 'user_id' not in session:
        return redirect(url_for('main.login'))
    
    note = Note.query.get_or_404(note_id)
    
    # Check ownership
    if note.user_id != session['user_id']:
        flash('Access denied', 'danger')
        return redirect(url_for('main.dashboard'))
    
    # Send deletion notification
    send_email(
        'Note Deleted - LifeBalance',
        session['email'],
        f'You deleted note: {note.title}'
    )
    
    db.session.delete(note)
    db.session.commit()
    
    flash('Note deleted successfully!', 'success')
    return redirect(url_for('main.dashboard'))

@bp.route('/api/notes/<int:note_id>/progress', methods=['POST'])
def update_progress(note_id):
    if 'user_id' not in session:
        return jsonify({'error': 'Unauthorized'}), 401
    
    note = Note.query.get_or_404(note_id)
    
    # Check ownership
    if note.user_id != session['user_id']:
        return jsonify({'error': 'Access denied'}), 403
    
    progress = request.json.get('progress', 0)
    note.progress = progress
    note.updated_at = datetime.utcnow()
    db.session.commit()
    
    # Send progress update notification
    send_email(
        'Progress Updated - LifeBalance',
        session['email'],
        f'Progress updated for "{note.title}": {progress}%'
    )
    
    return jsonify({'success': True, 'progress': progress})
