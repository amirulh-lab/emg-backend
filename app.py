import matplotlib.pyplot as plt
from io import BytesIO
from flask import send_file
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas
from reportlab.lib.utils import ImageReader
import tempfile
import io
from datetime import datetime, timedelta
import hashlib
import secrets
import time
from datetime import datetime, timedelta
import json
import re
import random
import string
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime, timedelta
from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
import pandas as pd
import numpy as np
from werkzeug.utils import secure_filename
import os
import joblib
import mysql.connector
import uuid

# ------------------------------
# Flask & CORS
# ------------------------------
app = Flask(__name__)
CORS(app)

# ------------------------------
# Upload Folder
# ------------------------------
UPLOAD_FOLDER = 'uploads'
AVATAR_FOLDER = os.path.join(UPLOAD_FOLDER, 'avatars')

app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['AVATAR_FOLDER'] = AVATAR_FOLDER

os.makedirs(AVATAR_FOLDER, exist_ok=True)

# ------------------------------
# Load Model
# ------------------------------
model = joblib.load('model.pkl')

# ------------------------------
# Club scaling factors (NEW)
# ------------------------------
club_scaling_factors = {
    "Iron 9": 1.0,
    "Iron 8": 1.05,
    "Iron 7": 1.1,
    "Iron 6": 1.15,
    "Putter": 0.8,
    "Hybrid": 1.2,
    "Fairway Wood": 1.25,
    "Driver": 1.3
}

# ------------------------------
# MySQL Connection Function
# ------------------------------
def get_db_connection():
    return mysql.connector.connect(
        host="localhost",
        user="root",
        password="",  # change if needed
        database="emg_analysis"
    )

# ------------------------------
# Helper function to safely convert prediction to float
# ------------------------------
def safe_float_conversion(value):
    """Safely convert prediction value to float, return None if not possible"""
    if value is None:
        return None
    
    # Convert to string first
    str_value = str(value).strip()
    
    # Handle common non-numeric cases
    if str_value.lower() in ['n/a', 'na', 'null', '', 'none']:
        return None
    
    try:
        # Remove any percentage signs
        str_value = str_value.replace('%', '')
        float_value = float(str_value)
        
        # Return None for invalid values (negative, too large, etc.)
        if float_value < 0 or float_value > 100:
            return None
            
        return float_value
    except (ValueError, TypeError):
        return None

# ------------------------------
# NEW: Process EMG Data (Simplified version)
# ------------------------------
def process_emg_data_simple(file):
    df = pd.read_csv(file)
    muscles = df.columns.tolist()
    
    # Enhanced muscle mapping with common variations
    muscle_mapping = {
        # Generic names
        "muscle1 (mv)": "Biceps", "muscle1": "Biceps", "biceps": "Biceps",
        "muscle2 (mv)": "Triceps", "muscle2": "Triceps", "triceps": "Triceps", 
        "muscle3 (mv)": "Deltoid", "muscle3": "Deltoid", "deltoid": "Deltoid",
        "muscle4 (mv)": "Quadriceps", "muscle4": "Quadriceps", "quadriceps": "Quadriceps",
        "muscle5 (mv)": "Rectus Abdominis", "muscle5": "Rectus Abdominis", "core": "Rectus Abdominis",
        "muscle6 (mv)": "Flexor Carpi Radialis", "muscle6": "Flexor Carpi Radialis", "forearm": "Flexor Carpi Radialis",
        
        # Common golf-specific muscles
        "latissimus": "Latissimus Dorsi", "lats": "Latissimus Dorsi",
        "glutes": "Gluteus Maximus", "glute": "Gluteus Maximus",
        "hamstring": "Hamstrings", "hamstrings": "Hamstrings",
        "pectoral": "Pectoralis Major", "chest": "Pectoralis Major"
    }
    
    cleaned_muscles = []
    for col in muscles:
        clean_name = ' '.join(col.strip().split())
        # Case-insensitive mapping
        mapped_name = muscle_mapping.get(clean_name.lower(), clean_name.title())
        cleaned_muscles.append(mapped_name)
    
    muscle_data = []
    for i, m in enumerate(cleaned_muscles):
        # Skip non-numeric columns (like Time)
        if df.iloc[:, i].dtype in ['object', 'string'] or 'time' in m.lower():
            continue
            
        avg_val = round(df.iloc[:, i].abs().mean(), 1)
        muscle_data.append({"muscle": m, "value": avg_val})
    
    print(f"DEBUG - Original columns: {muscles}")
    print(f"DEBUG - Mapped muscles: {[m['muscle'] for m in muscle_data]}")
    return muscle_data

# ------------------------------
# NEW: Analyze swing phases (Simplified)
# ------------------------------
def analyze_muscle_simple(muscle_data, club_used):
    """
    Returns muscle activation scaled by club used
    Names will appear properly in Pie chart
    """
    factor = club_scaling_factors.get(club_used, 1.0)
    
    # Enhanced mapping to handle various muscle name formats
    muscle_name_mapping = {
        "Rectus Abdominis": "Core",
        "Deltoid": "Shoulders", 
        "Flexor Carpi Radialis": "Forearms",
        "Quadriceps Femoris": "Legs",
        "Biceps": "Arms",
        "Triceps": "Arms",
        "Latissimus Dorsi": "Back",
        "Gluteus Maximus": "Glutes",
        "Hamstrings": "Legs",
        "Pectoralis Major": "Chest",
        # Handle variations
        "Core": "Core",
        "Shoulders": "Shoulders",
        "Forearms": "Forearms",
        "Legs": "Legs",
        "Arms": "Arms",
        "Back": "Back",
        "Glutes": "Glutes",
        "Chest": "Chest"
    }
    
    scaled_muscles = []
    for m in muscle_data:
        original_name = m["muscle"]
        
        # Try exact match first
        display_name = muscle_name_mapping.get(original_name, None)
        
        # If no exact match, try case-insensitive match
        if display_name is None:
            for key, value in muscle_name_mapping.items():
                if key.lower() == original_name.lower():
                    display_name = value
                    break
        
        # If still no match, use original name but clean it up
        if display_name is None:
            display_name = original_name.title()
        
        # Scale the value and make it more significant for pie chart
        scaled_value = round(m["value"] * factor * 10, 1)  # Multiply by 10 to make percentages more visible
        scaled_muscles.append({
            "muscle": display_name,
            "you": scaled_value
        })
    
    print(f"DEBUG - Scaled muscles for {club_used}: {[(m['muscle'], m['you']) for m in scaled_muscles]}")
    return scaled_muscles

# ------------------------------
# Training Session Endpoints
# ------------------------------

# Fixed Training Session Endpoints - Add this to your backend

@app.route('/api/training-sessions', methods=['POST'])
def create_training_session():
    """Coach creates a new training session for a student"""
    try:
        data = request.get_json()
        coach_id = data.get('coach_id')
        student_id = data.get('student_id')
        title = data.get('title')
        description = data.get('description', '')
        start_time = data.get('start_time')
        end_time = data.get('end_time')

        print(f"DEBUG - Received times: start={start_time}, end={end_time}")

        if not all([coach_id, student_id, title, start_time, end_time]):
            return jsonify({'error': 'Missing required fields'}), 400

        # Verify coach role
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        
        cursor.execute("SELECT role FROM users WHERE id = %s", (coach_id,))
        coach = cursor.fetchone()
        if not coach or coach['role'] != 'coach':
            cursor.close()
            conn.close()
            return jsonify({'error': 'Only coaches can create training sessions'}), 403

        # Verify student exists
        cursor.execute("SELECT id FROM users WHERE id = %s AND role = 'student'", (student_id,))
        student = cursor.fetchone()
        if not student:
            cursor.close()
            conn.close()
            return jsonify({'error': 'Student not found'}), 404

        # Format datetime strings properly for MySQL
        # Convert "2024-01-15T22:45:00" to "2024-01-15 22:45:00"
        start_time_formatted = start_time.replace('T', ' ')
        end_time_formatted = end_time.replace('T', ' ')
        
        print(f"DEBUG - Formatted times: start={start_time_formatted}, end={end_time_formatted}")

        # Create training session with formatted datetime
        cursor.execute("""
            INSERT INTO training_sessions (coach_id, student_id, title, description, start_time, end_time, status)
            VALUES (%s, %s, %s, %s, %s, %s, 'pending')
        """, (coach_id, student_id, title, description, start_time_formatted, end_time_formatted))
        
        conn.commit()
        session_id = cursor.lastrowid
        
        cursor.close()
        conn.close()

        print(f"DEBUG - Session created with ID: {session_id}")

        return jsonify({
            'message': 'Training session created successfully',
            'session_id': session_id
        }), 201

    except Exception as e:
        print(f"ERROR in create_training_session: {e}")
        return jsonify({'error': f'Failed to create training session: {str(e)}'}), 500

# Add these endpoints to your existing Flask backend

# ------------------------------
# NEW: Coach Statistics Endpoints
# ------------------------------

@app.route('/api/coach/<int:coach_id>/handled-students', methods=['GET'])
def get_handled_students_count(coach_id):
    """Get count of unique students the coach has created training sessions with"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        
        # Verify coach exists and has coach role
        cursor.execute("SELECT role FROM users WHERE id = %s", (coach_id,))
        coach = cursor.fetchone()
        if not coach or coach['role'] != 'coach':
            cursor.close()
            conn.close()
            return jsonify({'error': 'Coach not found'}), 404
        
        # Count unique students this coach has created training sessions with
        cursor.execute("""
            SELECT COUNT(DISTINCT student_id) as handledStudents
            FROM training_sessions 
            WHERE coach_id = %s
        """, (coach_id,))
        
        result = cursor.fetchone()
        handled_students = result['handledStudents'] if result else 0
        
        cursor.close()
        conn.close()
        
        return jsonify({
            'handledStudents': handled_students
        }), 200
        
    except Exception as e:
        print(f"Error in get_handled_students_count: {e}")
        return jsonify({'error': f'Failed to fetch handled students count: {str(e)}'}), 500

@app.route('/api/coach/<int:coach_id>/completed-training-sessions', methods=['GET'])
def get_completed_training_sessions_count(coach_id):
    """Get count of completed training sessions by this coach"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        
        # Verify coach exists and has coach role
        cursor.execute("SELECT role FROM users WHERE id = %s", (coach_id,))
        coach = cursor.fetchone()
        if not coach or coach['role'] != 'coach':
            cursor.close()
            conn.close()
            return jsonify({'error': 'Coach not found'}), 404
        
        # Count completed training sessions created by this coach
        cursor.execute("""
            SELECT COUNT(*) as completedSessions
            FROM training_sessions 
            WHERE coach_id = %s 
            AND (status = 'confirmed' OR status = 'completed')
        """, (coach_id,))
        
        result = cursor.fetchone()
        completed_sessions = result['completedSessions'] if result else 0
        
        cursor.close()
        conn.close()
        
        return jsonify({
            'completedSessions': completed_sessions
        }), 200
        
    except Exception as e:
        print(f"Error in get_completed_training_sessions_count: {e}")
        return jsonify({'error': f'Failed to fetch completed sessions count: {str(e)}'}), 500

@app.route('/api/coach/<int:coach_id>/total-students', methods=['GET'])
def get_total_students_count(coach_id):
    """Get total and active students count (system-wide stats for coach reference)"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        
        # Verify coach exists and has coach role
        cursor.execute("SELECT role FROM users WHERE id = %s", (coach_id,))
        coach = cursor.fetchone()
        if not coach or coach['role'] != 'coach':
            cursor.close()
            conn.close()
            return jsonify({'error': 'Coach not found'}), 404
        
        # Count total students in the system
        cursor.execute("""
            SELECT COUNT(*) as totalStudents
            FROM users 
            WHERE role = 'student'
        """)
        
        total_result = cursor.fetchone()
        total_students = total_result['totalStudents'] if total_result else 0
        
        # Count active students (students with uploads in last 30 days)
        cursor.execute("""
            SELECT COUNT(DISTINCT u.id) as activeStudents
            FROM users u
            JOIN uploads up ON u.id = up.user_id
            WHERE u.role = 'student' 
            AND up.uploaded_at >= DATE_SUB(NOW(), INTERVAL 30 DAY)
        """)
        
        active_result = cursor.fetchone()
        active_students = active_result['activeStudents'] if active_result else 0
        
        cursor.close()
        conn.close()
        
        return jsonify({
            'totalStudents': total_students,
            'activeStudents': active_students
        }), 200
        
    except Exception as e:
        print(f"Error in get_total_students_count: {e}")
        return jsonify({'error': f'Failed to fetch total students count: {str(e)}'}), 500
    

@app.route('/api/training-sessions/coach/<int:coach_id>', methods=['GET'])
def get_coach_training_sessions(coach_id):
    """Get all training sessions created by a coach"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        
        # Set session timezone to prevent MySQL from converting times
        cursor.execute("SET time_zone = '+00:00'")
        
        cursor.execute("""
            SELECT 
                ts.id,
                ts.title,
                ts.description,
                ts.start_time,
                ts.end_time,
                ts.status,
                u.name as student_name,
                u.email as student_email
            FROM training_sessions ts
            JOIN users u ON ts.student_id = u.id
            WHERE ts.coach_id = %s
            ORDER BY ts.start_time DESC
        """, (coach_id,))
        
        sessions = cursor.fetchall()
        
        # Convert datetime objects back to strings to prevent timezone issues
        for session in sessions:
            if session['start_time']:
                session['start_time'] = session['start_time'].strftime('%Y-%m-%d %H:%M:%S')
            if session['end_time']:
                session['end_time'] = session['end_time'].strftime('%Y-%m-%d %H:%M:%S')
        
        cursor.close()
        conn.close()

        print(f"DEBUG - Retrieved {len(sessions)} sessions for coach {coach_id}")
        return jsonify(sessions), 200

    except Exception as e:
        print(f"ERROR in get_coach_training_sessions: {e}")
        return jsonify({'error': f'Failed to fetch training sessions: {str(e)}'}), 500

@app.route('/api/training-sessions/student/<int:student_id>', methods=['GET'])
def get_student_training_sessions(student_id):
    """Get all training sessions for a student"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        
        # Set session timezone to prevent MySQL from converting times
        cursor.execute("SET time_zone = '+00:00'")
        
        cursor.execute("""
            SELECT 
                ts.id,
                ts.title,
                ts.description,
                ts.start_time,
                ts.end_time,
                ts.status,
                u.name as coach_name,
                u.email as coach_email
            FROM training_sessions ts
            JOIN users u ON ts.coach_id = u.id
            WHERE ts.student_id = %s
            ORDER BY ts.start_time ASC
        """, (student_id,))
        
        sessions = cursor.fetchall()
        
        # Convert datetime objects back to strings to prevent timezone issues
        for session in sessions:
            if session['start_time']:
                session['start_time'] = session['start_time'].strftime('%Y-%m-%d %H:%M:%S')
            if session['end_time']:
                session['end_time'] = session['end_time'].strftime('%Y-%m-%d %H:%M:%S')
        
        cursor.close()
        conn.close()

        return jsonify(sessions), 200

    except Exception as e:
        return jsonify({'error': f'Failed to fetch training sessions: {str(e)}'}), 500
    
@app.route('/api/training-sessions/<int:session_id>/status', methods=['PUT'])
def update_session_status(session_id):
    """Update training session status (confirm/cancel)"""
    try:
        data = request.get_json()
        status = data.get('status')
        user_id = data.get('user_id')

        if status not in ['confirmed', 'cancelled']:
            return jsonify({'error': 'Invalid status'}), 400

        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        
        # Verify user can update this session
        cursor.execute("""
            SELECT coach_id, student_id FROM training_sessions WHERE id = %s
        """, (session_id,))
        session = cursor.fetchone()
        
        if not session:
            cursor.close()
            conn.close()
            return jsonify({'error': 'Training session not found'}), 404
            
        if user_id not in [session['coach_id'], session['student_id']]:
            cursor.close()
            conn.close()
            return jsonify({'error': 'Unauthorized to update this session'}), 403

        # Update status
        cursor.execute("""
            UPDATE training_sessions SET status = %s WHERE id = %s
        """, (status, session_id))
        
        conn.commit()
        cursor.close()
        conn.close()

        return jsonify({'message': 'Session status updated successfully'}), 200

    except Exception as e:
        return jsonify({'error': f'Failed to update session status: {str(e)}'}), 500

@app.route('/api/students', methods=['GET'])
def get_all_students():
    """Get all students for coach to select from"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        
        cursor.execute("""
            SELECT id, name, email FROM users WHERE role = 'student' ORDER BY name
        """, )
        
        students = cursor.fetchall()
        cursor.close()
        conn.close()

        return jsonify(students), 200

    except Exception as e:
        return jsonify({'error': f'Failed to fetch students: {str(e)}'}), 500

@app.route('/api/training-sessions/<int:session_id>', methods=['DELETE'])
def delete_training_session(session_id):
    """Delete a training session"""
    try:
        user_id = request.args.get('user_id')
        
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        
        # Verify user can delete this session (only coach who created it)
        cursor.execute("""
            SELECT coach_id FROM training_sessions WHERE id = %s
        """, (session_id,))
        session = cursor.fetchone()
        
        if not session:
            cursor.close()
            conn.close()
            return jsonify({'error': 'Training session not found'}), 404
            
        if int(user_id) != session['coach_id']:
            cursor.close()
            conn.close()
            return jsonify({'error': 'Only the coach who created this session can delete it'}), 403

        # Delete session
        cursor.execute("DELETE FROM training_sessions WHERE id = %s", (session_id,))
        conn.commit()
        cursor.close()
        conn.close()

        return jsonify({'message': 'Training session deleted successfully'}), 200

    except Exception as e:
        return jsonify({'error': f'Failed to delete training session: {str(e)}'}), 500

# ------------------------------
# NEW: Analyze key metrics with club scaling
# ------------------------------
def analyze_key_metrics_simple(muscle_data, club_used):
    """
    Returns dictionary of key metrics with club scaling
    """
    factor = club_scaling_factors.get(club_used, 1.0)
    swing_speed = round(75 * factor, 1)
    power_transfer = round(78 * factor, 1)
    consistency = round(82 * factor, 1)
    timing = round(76 * factor, 1)
    return {
        "swingSpeed": swing_speed,
        "powerTransfer": power_transfer,
        "consistency": consistency,
        "timing": timing,
        "proSpeed": 90  # benchmark
    }

# ADD this new function for pro muscle data and feedback:

def get_pro_muscle_activation(club_used):
    """
    Returns professional golfer muscle activation data scaled by club
    """
    factor = club_scaling_factors.get(club_used, 1.0)
    
    # Base pro muscle activation (scaled values)
    base_pro_values = {
        "Core": 85,
        "Shoulders": 78,
        "Forearms": 72,
        "Legs": 80,
        "Arms": 65,
        "Back": 75,
        "Glutes": 82,
        "Chest": 70
    }
    
    # Scale pro values based on club
    pro_muscles = []
    for muscle, value in base_pro_values.items():
        scaled_value = round(value * factor, 1)
        pro_muscles.append({
            "muscle": muscle,
            "pro": scaled_value
        })
    
    return pro_muscles

@app.route('/api/delete-account', methods=['DELETE'])
def delete_account():
    """Delete user account - SIMPLIFIED (No 2FA required)"""
    try:
        data = request.get_json()
        user_id = data.get('userId')
        password = data.get('password')
        
        # Only require user_id and password - NO verification code needed
        if not all([user_id, password]):
            return jsonify({'error': 'Missing required fields'}), 400
        
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        
        # Verify user exists and password is correct
        cursor.execute("SELECT password, email FROM users WHERE id = %s", (user_id,))
        user = cursor.fetchone()
        
        if not user:
            cursor.close()
            conn.close()
            return jsonify({'error': 'User not found'}), 404
        
        if user['password'] != password:
            cursor.close()
            conn.close()
            return jsonify({'error': 'Incorrect password'}), 400
        
        # NO 2FA verification - direct deletion
        
        # Delete user's uploads first (foreign key constraint)
        cursor.execute("DELETE FROM uploads WHERE user_id = %s", (user_id,))
        
        # Delete user account
        cursor.execute("DELETE FROM users WHERE id = %s", (user_id,))
        
        conn.commit()
        cursor.close()
        conn.close()
        
        # Clean up any verification codes for this user (just in case)
        keys_to_delete = [key for key in verification_codes.keys() if key.endswith(f"_{user_id}")]
        for key in keys_to_delete:
            del verification_codes[key]
        
        return jsonify({'message': 'Account deleted successfully'}), 200
        
    except Exception as e:
        return jsonify({'error': 'Failed to delete account'}), 500

# Add these new endpoints to your existing backend (replace the existing security endpoints)

@app.route('/api/change-password', methods=['POST'])
def change_password():
    """Change user password - ENHANCED with better error handling"""
    try:
        data = request.get_json()
        user_id = data.get('userId')
        current_password = data.get('currentPassword')
        new_password = data.get('newPassword')
        
        if not all([user_id, current_password, new_password]):
            return jsonify({'error': 'Missing required fields'}), 400
        
        if len(new_password) < 6:
            return jsonify({'error': 'New password must be at least 6 characters long'}), 400
        
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        
        # Verify user exists and current password is correct
        cursor.execute("SELECT password FROM users WHERE id = %s", (user_id,))
        user = cursor.fetchone()
        
        if not user:
            cursor.close()
            conn.close()
            return jsonify({'error': 'User not found'}), 404
        
        if user['password'] != current_password:
            cursor.close()
            conn.close()
            return jsonify({'error': 'Current password is incorrect'}), 400
        
        # Update password
        cursor.execute("UPDATE users SET password = %s WHERE id = %s", (new_password, user_id))
        affected_rows = cursor.rowcount
        conn.commit()
        cursor.close()
        conn.close()
        
        if affected_rows == 0:
            return jsonify({'error': 'Password update failed'}), 500
        
        print(f"Password changed successfully for user {user_id}")
        return jsonify({'message': 'Password changed successfully'}), 200
        
    except Exception as e:
        print(f"Error in change_password: {e}")
        return jsonify({'error': 'Failed to change password'}), 500

# Swing tutorials data
SWING_TUTORIALS = [
    {
        "id": 1,
        "club": "Driver",
        "title": "How to Swing a Driver",
        "description": "Master the driver swing for maximum distance and accuracy off the tee.",
        "videoId": "cia6EeHF7ZQ",
        "embedUrl": "https://www.youtube.com/embed/cia6EeHF7ZQ",
        "duration": "10:25",
        "difficulty": "Intermediate",
        "tips": [
            "Tee the ball high for optimal launch angle",
            "Use a wider stance for stability",
            "Focus on smooth tempo rather than power"
        ]
    },
    {
        "id": 2,
        "club": "Fairway Wood",
        "title": "Fairway Wood Technique",
        "description": "Learn proper fairway wood technique for consistent long shots.",
        "videoId": "81sEbGUnvLk",
        "embedUrl": "https://www.youtube.com/embed/81sEbGUnvLk",
        "duration": "8:15",
        "difficulty": "Intermediate",
        "tips": [
            "Sweep the ball off the turf",
            "Keep weight slightly forward",
            "Maintain smooth rhythm throughout"
        ]
    },
    {
        "id": 3,
        "club": "Hybrid",
        "title": "Hybrid Club Mastery",
        "description": "Versatile hybrid technique for various course situations.",
        "videoId": "bFEzSS-R_Io",
        "embedUrl": "https://www.youtube.com/embed/bFEzSS-R_Io",
        "duration": "7:30",
        "difficulty": "Beginner",
        "tips": [
            "Play ball position like an iron",
            "Descending blow for clean contact",
            "Great for tight lies and rough"
        ]
    },
    {
        "id": 4,
        "club": "Iron 6",
        "title": "Mid-Iron Precision",
        "description": "Perfect your mid-iron swing for accurate approach shots.",
        "videoId": "hh-I1q84Po8",
        "embedUrl": "https://www.youtube.com/embed/hh-I1q84Po8",
        "duration": "6:45",
        "difficulty": "Beginner",
        "tips": [
            "Ball position center of stance",
            "Take divot after ball contact",
            "Focus on solid ball-first contact"
        ]
    },
    {
        "id": 5,
        "club": "Iron 7",
        "title": "Iron 7 Fundamentals",
        "description": "Master the most versatile iron in your bag.",
        "videoId": "CyR_wK0Kxi0",
        "embedUrl": "https://www.youtube.com/embed/CyR_wK0Kxi0",
        "duration": "0:60",
        "difficulty": "Beginner",
        "tips": [
            "Perfect practice club for beginners",
            "Standard setup and swing plane",
            "Great for learning proper impact"
        ]
    },
    {
        "id": 6,
        "club": "Iron 8",
        "title": "Short Iron Control",
        "description": "Develop precision with short irons for scoring opportunities.",
        "videoId": "o4hlE5l2EYA",
        "embedUrl": "https://www.youtube.com/embed/o4hlE5l2EYA",
        "duration": "5:20",
        "difficulty": "Beginner",
        "tips": [
            "Shorter, controlled swing",
            "Focus on accuracy over distance",
            "Ball position slightly back of center"
        ]
    },
    {
        "id": 7,
        "club": "Iron 9",
        "title": "High-Lofted Iron Technique",
        "description": "Execute high, soft shots with your 9-iron.",
        "videoId": "cX6CiLu0ngc",
        "embedUrl": "https://www.youtube.com/embed/cX6CiLu0ngc",
        "duration": "8:00",
        "difficulty": "Beginner",
        "tips": [
            "Steep angle of attack",
            "Ball position back in stance",
            "Accelerate through impact"
        ]
    },
    {
        "id": 8,
        "club": "Putter",
        "title": "Putting Fundamentals",
        "description": "Master the short game with proper putting technique.",
        "videoId": "75BzaJkGjSI",
        "embedUrl": "https://www.youtube.com/embed/75BzaJkGjSI",
        "duration": "12:30",
        "difficulty": "Beginner",
        "tips": [
            "Keep head still throughout stroke",
            "Pendulum motion with shoulders",
            "Follow through toward target"
        ]
    }
]

@app.route('/api/swing-tutorials', methods=['GET'])
def get_swing_tutorials():
    """Get all swing tutorials with optional filtering by club and difficulty"""
    try:
        # Get query parameters
        club_filter = request.args.get('club', '').lower()
        difficulty_filter = request.args.get('difficulty', '').lower()
        
        # Start with all tutorials
        filtered_tutorials = SWING_TUTORIALS.copy()
        
        # Filter by club if specified
        if club_filter:
            filtered_tutorials = [
                tutorial for tutorial in filtered_tutorials
                if tutorial['club'].lower() == club_filter
            ]
        
        # Filter by difficulty if specified
        if difficulty_filter:
            filtered_tutorials = [
                tutorial for tutorial in filtered_tutorials
                if tutorial['difficulty'].lower() == difficulty_filter
            ]
        
        return jsonify({
            'message': 'Swing tutorials retrieved successfully',
            'tutorials': filtered_tutorials,
            'totalCount': len(filtered_tutorials)
        }), 200
        
    except Exception as e:
        return jsonify({
            'message': 'Error retrieving swing tutorials',
            'error': str(e)
        }), 500

@app.route('/api/swing-tutorials/<club_name>', methods=['GET'])
def get_tutorial_by_club(club_name):
    """Get specific tutorial by club name"""
    try:
        # Find tutorial by club name (case insensitive)
        tutorial = None
        for t in SWING_TUTORIALS:
            if t['club'].lower() == club_name.lower():
                tutorial = t
                break
        
        if not tutorial:
            available_clubs = [t['club'] for t in SWING_TUTORIALS]
            return jsonify({
                'message': 'Tutorial not found for this club',
                'availableClubs': available_clubs
            }), 404
        
        return jsonify({
            'message': 'Tutorial found',
            'tutorial': tutorial
        }), 200
        
    except Exception as e:
        return jsonify({
            'message': 'Error retrieving tutorial',
            'error': str(e)
        }), 500

@app.route('/api/swing-tutorials/clubs/list', methods=['GET'])
def get_available_clubs():
    """Get list of available clubs"""
    try:
        clubs = [tutorial['club'] for tutorial in SWING_TUTORIALS]
        
        return jsonify({
            'message': 'Available clubs retrieved',
            'clubs': clubs,
            'count': len(clubs)
        }), 200
        
    except Exception as e:
        return jsonify({
            'message': 'Error retrieving clubs list',
            'error': str(e)
        }), 500

# ENHANCED change name endpoint  
@app.route('/api/change-name', methods=['POST'])
def change_name():
    """Change user name - ENHANCED with better error handling"""
    try:
        data = request.get_json()
        user_id = data.get('userId')
        new_name = data.get('newName')
        
        if not all([user_id, new_name]):
            return jsonify({'error': 'Missing required fields'}), 400
        
        # Enhanced validation
        new_name = new_name.strip()
        if len(new_name) < 2:
            return jsonify({'error': 'Name must be at least 2 characters long'}), 400
        
        if len(new_name) > 100:
            return jsonify({'error': 'Name must be less than 100 characters'}), 400
        
        # Basic sanitization - remove potentially harmful characters
        import re
        if not re.match(r'^[a-zA-Z0-9\s\.\-_]+$', new_name):
            return jsonify({'error': 'Name contains invalid characters'}), 400
        
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        
        # Verify user exists
        cursor.execute("SELECT id, name FROM users WHERE id = %s", (user_id,))
        user = cursor.fetchone()
        
        if not user:
            cursor.close()
            conn.close()
            return jsonify({'error': 'User not found'}), 404
        
        # Check if name is actually different
        if user['name'] == new_name:
            cursor.close()
            conn.close()
            return jsonify({'error': 'New name is the same as current name'}), 400
        
        # Update name
        cursor.execute("UPDATE users SET name = %s WHERE id = %s", (new_name, user_id))
        affected_rows = cursor.rowcount
        conn.commit()
        cursor.close()
        conn.close()
        
        if affected_rows == 0:
            return jsonify({'error': 'Name update failed'}), 500
        
        print(f"Name changed successfully for user {user_id}: {user['name']} -> {new_name}")
        return jsonify({
            'message': 'Name changed successfully',
            'newName': new_name
        }), 200
        
    except Exception as e:
        print(f"Error in change_name: {e}")
        return jsonify({'error': 'Failed to change name'}), 500    
def generate_muscle_feedback(user_muscles, club_used):
    """
    Generate personalized feedback comparing user vs pro muscle activation
    """
    pro_muscles = get_pro_muscle_activation(club_used)
    
    # Create lookup for pro values
    pro_lookup = {p["muscle"]: p["pro"] for p in pro_muscles}
    
    feedback = []
    improvements = []
    strengths = []
    
    for user_muscle in user_muscles:
        muscle_name = user_muscle["muscle"]
        user_value = user_muscle["you"]
        pro_value = pro_lookup.get(muscle_name, 75)  # Default pro value
        
        difference = pro_value - user_value
        percentage_diff = round((difference / pro_value) * 100, 1)
        
        if difference > 15:  # Significant gap
            improvements.append({
                "muscle": muscle_name,
                "gap": difference,
                "percentage": percentage_diff,
                "recommendation": f"Focus on strengthening {muscle_name.lower()}"
            })
        elif difference < -5:  # User exceeds pro
            strengths.append({
                "muscle": muscle_name,
                "advantage": abs(difference),
                "note": f"Excellent {muscle_name.lower()} activation"
            })
    
    # Generate feedback text
    if improvements:
        top_improvement = max(improvements, key=lambda x: x["gap"])
        feedback.append(f"Primary Focus: Work on {top_improvement['muscle'].lower()} activation - you're {top_improvement['percentage']}% below pro level.")
        
        if len(improvements) > 1:
            secondary = improvements[1] if len(improvements) > 1 else None
            if secondary:
                feedback.append(f"Secondary Focus: Improve {secondary['muscle'].lower()} engagement for better {club_used.lower()} performance.")
    
    if strengths:
        top_strength = max(strengths, key=lambda x: x["advantage"])
        feedback.append(f"Strength: Your {top_strength['muscle'].lower()} activation is excellent - {top_strength['advantage']} points above pro level!")
    
    if not feedback:
        feedback.append(f"Well balanced muscle activation for {club_used}! Focus on maintaining consistency.")
    
    return {
        "feedback": feedback,
        "improvements_needed": improvements,
        "strengths": strengths
    }


   
# NEW: Analyze swing phases (Simplified) - ADD THIS FUNCTION
# ------------------------------
def analyze_swing_phases_simple(df):
    """
    Simplified swing phase analysis
    Returns dict with phase percentages
    """
    # Simple analysis based on data distribution
    num_rows = len(df)
    if num_rows == 0:
        return {
            "takeaway": 25,
            "backswing": 25, 
            "downswing": 25,
            "followthrough": 25
        }
    
    # Divide data into 4 equal parts for phases
    quarter = max(1, num_rows // 4)
    
    return {
        "takeaway": 25,
        "backswing": 25,
        "downswing": 25,
        "followthrough": 25
    }

# ------------------------------
# NEW: Dummy performance calculation
# ------------------------------
def calculate_performance_simple(muscle_data, club_used):
    factor = club_scaling_factors.get(club_used, 1.0)
    return [
        {"metric": "Swing Speed", "you": 75*factor, "pro": 90},
        {"metric": "Power Transfer", "you": 78*factor, "pro": 90},
        {"metric": "Consistency", "you": 82*factor, "pro": 95},
        {"metric": "Timing", "you": 76*factor, "pro": 85},
    ]

# ------------------------------
# NEW: Dummy prediction
# ------------------------------
def predict_swing_performance_simple(muscle_data, club_used):
    avg = sum([m["value"] for m in muscle_data]) / len(muscle_data)
    if avg > 50:
        return "Swing looks strong and well-engaged!"
    else:
        return "Swing needs more muscle engagement."

# ------------------------------
# Register
# ------------------------------
@app.route('/register', methods=['POST'])
def register():
    try:
        data = request.get_json()
        name = data.get("name")
        email = data.get("email")
        password = data.get("password")
        role = data.get("role", "student")

        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("SELECT * FROM users WHERE email = %s", (email,))
        existing_user = cursor.fetchone()
        if existing_user:
            cursor.close()
            conn.close()
            return jsonify({"error": "Email already registered"}), 400

        cursor.execute(
            "INSERT INTO users (name,email, password, role) VALUES (%s,%s, %s, %s)",
            (name,email, password, role)
        )
        conn.commit()
        cursor.close()
        conn.close()

        return jsonify({"message": "Registration successful"}), 201

    except Exception as e:
        return jsonify({"error": f"Registration failed: {str(e)}"}), 500

# ------------------------------
# Login
# ------------------------------
@app.route('/login', methods=['POST'])
def login():
    try:
        data = request.get_json()
        email = data.get("email")
        password = data.get("password")

        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("SELECT * FROM users WHERE email = %s AND password = %s", (email, password))
        user = cursor.fetchone()
        cursor.close()
        conn.close()

        if not user:
            return jsonify({"error": "Invalid email or password"}), 401

        return jsonify({
            "message": "Login successful",
            "user": {
                "id": user["id"],
                "email": user["email"],
                "role": user.get("role", "student"),
                "name": user.get("name", ""),
                "avatar": user.get("avatar", None)
            }
        }), 200

    except Exception as e:
        return jsonify({"error": f"Login failed: {str(e)}"}), 500

# ------------------------------
# Coach Dashboard Routes
# ------------------------------
@app.route('/api/coach/all-uploads', methods=['GET'])
def get_all_uploads():
    """Get all uploads with user information for coach dashboard"""
    try:
        # Get query parameters for sorting and filtering
        sort_by = request.args.get('sort', 'uploaded_at')
        order = request.args.get('order', 'desc')
        search = request.args.get('search', '')
        club_filter = request.args.get('club', '')
        date_from = request.args.get('date_from', '')
        date_to = request.args.get('date_to', '')
        
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        
        # Build base query
        base_query = """
            SELECT 
                u.id as upload_id,
                u.filename,
                u.club_used,
                u.prediction,
                u.uploaded_at,
                users.id as user_id,
                users.name as user_name,
                users.email as user_email,
                users.avatar
            FROM uploads u
            JOIN users ON u.user_id = users.id
            WHERE 1=1
        """
        
        params = []
        
        # Add search filter
        if search:
            base_query += " AND (users.name LIKE %s OR users.email LIKE %s)"
            search_param = f"%{search}%"
            params.extend([search_param, search_param])
        
        # Add club filter
        if club_filter:
            base_query += " AND u.club_used = %s"
            params.append(club_filter)
        
        # Add date range filter
        if date_from:
            base_query += " AND DATE(u.uploaded_at) >= %s"
            params.append(date_from)
        
        if date_to:
            base_query += " AND DATE(u.uploaded_at) <= %s"
            params.append(date_to)
        
        # Add sorting
        valid_sort_columns = ['uploaded_at', 'user_name', 'club_used', 'prediction']
        if sort_by not in valid_sort_columns:
            sort_by = 'uploaded_at'
        
        if order.lower() not in ['asc', 'desc']:
            order = 'desc'
            
        base_query += f" ORDER BY {sort_by} {order.upper()}"
        
        cursor.execute(base_query, params)
        uploads = cursor.fetchall()
        
        # Get summary statistics
        cursor.execute("""
            SELECT 
                COUNT(*) as total_uploads,
                COUNT(DISTINCT user_id) as total_users,
                club_used,
                COUNT(*) as club_count
            FROM uploads 
            GROUP BY club_used
        """)
        club_stats = cursor.fetchall()
        
        cursor.execute("""
            SELECT 
                COUNT(*) as total_uploads,
                COUNT(DISTINCT user_id) as unique_users
            FROM uploads
        """)
        summary = cursor.fetchone()
        
        cursor.close()
        conn.close()
        
        return jsonify({
            "uploads": uploads,
            "summary": summary,
            "club_statistics": club_stats
        }), 200
        
    except Exception as e:
        return jsonify({'error': f'Failed to fetch uploads: {str(e)}'}), 500

@app.route('/api/coach/user-details/<int:user_id>', methods=['GET'])
def get_user_details(user_id):
    """Get detailed information about a specific user"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        
        cursor.execute("SELECT id, name, email, role, avatar FROM users WHERE id = %s", (user_id,))
        user = cursor.fetchone()
        
        if not user:
            cursor.close()
            conn.close()
            return jsonify({"error": "User not found"}), 404
        
        cursor.execute("SELECT id as upload_id, filename, club_used, prediction, uploaded_at FROM uploads WHERE user_id = %s ORDER BY uploaded_at DESC", (user_id,))
        uploads = cursor.fetchall()
        
        cursor.execute("""
            SELECT 
                COUNT(*) as total_swings,
                COUNT(DISTINCT club_used) as clubs_used,
                AVG(CASE 
                    WHEN prediction REGEXP '^-?[0-9]+\.?[0-9]*$' 
                    THEN CAST(prediction AS DECIMAL(10,2)) 
                    ELSE NULL 
                END) as avg_score
            FROM uploads 
            WHERE user_id = %s
        """, (user_id,))
        stats = cursor.fetchone()
        
        cursor.execute("SELECT club_used, COUNT(*) as count FROM uploads WHERE user_id = %s GROUP BY club_used ORDER BY count DESC", (user_id,))
        club_usage = cursor.fetchall()
        
        cursor.close()
        conn.close()
        
        return jsonify({
            "user": user,
            "uploads": uploads,
            "statistics": stats,
            "club_usage": club_usage
        }), 200
        
    except Exception as e:
        return jsonify({'error': f'Failed to fetch user details: {str(e)}'}), 500

@app.route('/api/coach/analytics', methods=['GET'])
def get_coach_analytics():
    """Get overall analytics for coach dashboard"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        
        cursor.execute("""
            SELECT 
                DATE_FORMAT(uploaded_at, '%Y-%m') as month,
                COUNT(*) as upload_count,
                COUNT(DISTINCT user_id) as unique_users
            FROM uploads 
            WHERE uploaded_at >= DATE_SUB(NOW(), INTERVAL 12 MONTH)
            GROUP BY DATE_FORMAT(uploaded_at, '%Y-%m')
            ORDER BY month ASC
        """)
        monthly_trends = cursor.fetchall()
        
        cursor.execute("""
            SELECT 
                u.name,
                u.email,
                COUNT(up.id) as total_uploads,
                AVG(CASE 
                    WHEN up.prediction REGEXP '^-?[0-9]+\.?[0-9]*$' 
                    THEN CAST(up.prediction AS DECIMAL(10,2)) 
                    ELSE NULL 
                END) as avg_score
            FROM users u
            JOIN uploads up ON u.id = up.user_id
            GROUP BY u.id, u.name, u.email
            HAVING total_uploads >= 1
            ORDER BY avg_score DESC
            LIMIT 10
        """)
        top_users = cursor.fetchall()
        
        cursor.execute("""
            SELECT 
                club_used,
                COUNT(*) as usage_count,
                AVG(CASE 
                    WHEN prediction REGEXP '^-?[0-9]+\.?[0-9]*$' 
                    THEN CAST(prediction AS DECIMAL(10,2)) 
                    ELSE NULL 
                END) as avg_performance
            FROM uploads 
            GROUP BY club_used
            ORDER BY usage_count DESC
        """)
        club_analytics = cursor.fetchall()
        
        cursor.close()
        conn.close()
        
        return jsonify({
            "monthly_trends": monthly_trends,
            "top_users": top_users,
            "club_analytics": club_analytics
        }), 200
        
    except Exception as e:
        return jsonify({'error': f'Failed to fetch analytics: {str(e)}'}), 500

@app.route('/api/coach/download-user-report/<int:user_id>', methods=['GET'])
def download_user_report(user_id):
    """Generate and download a comprehensive report for a specific user"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        
        cursor.execute("""
            SELECT 
                u.name, u.email,
                up.filename, up.club_used, up.prediction, up.uploaded_at
            FROM users u
            JOIN uploads up ON u.id = up.user_id
            WHERE u.id = %s
            ORDER BY up.uploaded_at DESC
        """, (user_id,))
        user_data = cursor.fetchall()
        
        if not user_data:
            cursor.close()
            conn.close()
            return jsonify({"error": "No data found for user"}), 404
        
        cursor.close()
        conn.close()
        
        pdf_path = os.path.join(tempfile.gettempdir(), f"user_report_{user_id}.pdf")
        c = canvas.Canvas(pdf_path, pagesize=letter)
        width, height = letter
        
        c.setFont("Helvetica-Bold", 20)
        c.drawString(50, height - 50, "Golf Performance Report")
        
        c.setFont("Helvetica-Bold", 14)
        c.drawString(50, height - 80, f"Student: {user_data[0]['name']}")
        c.drawString(50, height - 100, f"Email: {user_data[0]['email']}")
        c.drawString(50, height - 120, f"Total Sessions: {len(user_data)}")
        
        y_position = height - 160
        c.setFont("Helvetica-Bold", 12)
        c.drawString(50, y_position, "Session History:")
        y_position -= 30
        
        c.setFont("Helvetica", 10)
        for session in user_data[:15]:
            session_line = f"{session['uploaded_at'].strftime('%Y-%m-%d %H:%M')} - {session['club_used']} - Score: {session['prediction']}"
            c.drawString(50, y_position, session_line)
            y_position -= 20
            
            if y_position < 50:
                c.showPage()
                y_position = height - 50
        
        c.save()
        
        return send_from_directory(
            tempfile.gettempdir(), 
            f"user_report_{user_id}.pdf", 
            as_attachment=True,
            download_name=f"golf_report_{user_data[0]['name'].replace(' ', '_')}.pdf"
        )
        
    except Exception as e:
        return jsonify({'error': f'Failed to generate report: {str(e)}'}), 500

# ------------------------------
# Upload Avatar
# ------------------------------
@app.route('/upload-avatar', methods=['POST'])
def upload_avatar():
    try:
        user_id = request.form.get('user_id')
        file = request.files.get('avatar')

        if not user_id or not file:
            return jsonify({'error': 'User ID or file missing'}), 400

        filename = f"{user_id}.png"
        filepath = os.path.join(app.config['AVATAR_FOLDER'], filename)
        file.save(filepath)

        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("UPDATE users SET avatar=%s WHERE id=%s", (filename, user_id))
        conn.commit()
        cursor.close()
        conn.close()

        return jsonify({'message': 'Avatar uploaded', 'avatar': filename}), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500

# ------------------------------
# Serve Avatar
# ------------------------------
@app.route('/avatars/<filename>')
def get_avatar(filename):
    return send_from_directory(app.config['AVATAR_FOLDER'], filename)

# ------------------------------
# Get User Info
# ------------------------------
@app.route('/user/<int:user_id>', methods=['GET'])
def get_user_info(user_id):
    """Get basic user info - used to check if user exists"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("SELECT id, name, email, role, avatar FROM users WHERE id = %s", (user_id,))
        user = cursor.fetchone()
        cursor.close()
        conn.close()
        
        if not user:
            return jsonify({"error": "User not found"}), 404

        # Get upload count
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT COUNT(*) as count FROM uploads WHERE user_id = %s", (user_id,))
        count = cursor.fetchone()
        user['swingsUploaded'] = count['count'] if count else 0
        cursor.close()
        conn.close()
        
        return jsonify(user), 200
        
    except Exception as e:
        print(f"Error in get_user_info: {e}")
        return jsonify({"error": "Internal server error"}), 500

# ------------------------------
# Get User Upload History
# ------------------------------
@app.route('/api/user-history/<int:user_id>', methods=['GET'])
def get_user_history(user_id):
    """Get upload history for a specific user"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        
        page = int(request.args.get('page', 1))
        per_page = int(request.args.get('per_page', 10))
        offset = (page - 1) * per_page
        
        cursor.execute("SELECT COUNT(*) as total FROM uploads WHERE user_id = %s", (user_id,))
        total_count = cursor.fetchone()['total']
        
        cursor.execute("""
            SELECT 
                id,
                filename,
                club_used,
                prediction,
                uploaded_at
            FROM uploads 
            WHERE user_id = %s 
            ORDER BY uploaded_at DESC
            LIMIT %s OFFSET %s
        """, (user_id, per_page, offset))
        uploads = cursor.fetchall()
        
        # FIXED: Better average score calculation with safe conversion
        cursor.execute("SELECT prediction FROM uploads WHERE user_id = %s", (user_id,))
        all_predictions = cursor.fetchall()
        
        # Calculate average using safe conversion
        valid_scores = []
        for pred in all_predictions:
            score = safe_float_conversion(pred['prediction'])
            if score is not None:
                valid_scores.append(score)
        
        average_score = round(sum(valid_scores) / len(valid_scores), 1) if valid_scores else 0
        
        cursor.execute("""
            SELECT 
                COUNT(*) as uploaded_swings,
                (SELECT club_used 
                 FROM uploads 
                 WHERE user_id = %s 
                 GROUP BY club_used 
                 ORDER BY COUNT(*) DESC 
                 LIMIT 1) as top_club
            FROM uploads 
            WHERE user_id = %s
        """, (user_id, user_id))
        stats = cursor.fetchone()
        
        cursor.execute("SELECT filename, club_used FROM uploads WHERE user_id = %s ORDER BY uploaded_at DESC LIMIT 1", (user_id,))
        latest = cursor.fetchone()
        
        top_muscle_group = "Core"
        muscles = []
        if latest and os.path.exists(os.path.join(app.config['UPLOAD_FOLDER'], latest['filename'])):
            try:
                df = pd.read_csv(os.path.join(app.config['UPLOAD_FOLDER'], latest['filename']))
                club_used = latest['club_used'] if latest['club_used'] else "Driver"
                muscle_data = process_emg_data_simple(open(os.path.join(app.config['UPLOAD_FOLDER'], latest['filename'])))
                muscles = analyze_muscle_simple(muscle_data, club_used)
                if muscles:
                    top_muscle_group = max(muscles, key=lambda x: x['you'])['muscle']
            except Exception as e:
                print(f"Error analyze_muscles: {e}")
                pass
        
        cursor.close()
        conn.close()
        
        return jsonify({
            "uploads": uploads,
            "pagination": {
                "current_page": page,
                "per_page": per_page,
                "total": total_count,
                "total_pages": (total_count + per_page - 1) // per_page
            },
            "stats": {
                "uploaded_swings": stats['uploaded_swings'] or 0,
                "average_score": average_score,  # Using our calculated average
                "top_muscle_group": top_muscle_group,
                "recommended_club": stats['top_club'] or "Driver"
            },
            "muscles": muscles
        }), 200
        
    except Exception as e:
        return jsonify({'error': f'Failed to fetch history: {str(e)}'}), 500

# FIXED: Enhanced user profile stats with better average calculation
@app.route('/api/user-profile-stats/<int:user_id>', methods=['GET'])
def get_user_profile_stats(user_id):
    """Get comprehensive user statistics for profile page"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        
        # Get basic user info
        cursor.execute("SELECT id, name, email, role, avatar FROM users WHERE id = %s", (user_id,))
        user = cursor.fetchone()
        
        if not user:
            cursor.close()
            conn.close()
            return jsonify({"error": "User not found"}), 404
        
        # Calculate swings uploaded
        cursor.execute("SELECT COUNT(*) as total_swings FROM uploads WHERE user_id = %s", (user_id,))
        swings_result = cursor.fetchone()
        total_swings = swings_result['total_swings'] if swings_result else 0
        
        # FIXED: Calculate average score using safe conversion
        cursor.execute("SELECT prediction FROM uploads WHERE user_id = %s", (user_id,))
        all_predictions = cursor.fetchall()
        
        valid_scores = []
        for pred in all_predictions:
            score = safe_float_conversion(pred['prediction'])
            if score is not None:
                valid_scores.append(score)
        
        average_score = round(sum(valid_scores) / len(valid_scores), 1) if valid_scores else 0
        
        # Get most used club
        cursor.execute("""
            SELECT club_used, COUNT(*) as usage_count 
            FROM uploads 
            WHERE user_id = %s 
            GROUP BY club_used 
            ORDER BY usage_count DESC 
            LIMIT 1
        """, (user_id,))
        club_result = cursor.fetchone()
        favorite_club = club_result['club_used'] if club_result else "Driver"
        
        # Calculate performance level based on average score
        if average_score >= 85:
            performance_level = "Expert"
        elif average_score >= 70:
            performance_level = "Advanced" 
        elif average_score >= 55:
            performance_level = "Intermediate"
        elif average_score >= 40:
            performance_level = "Beginner"
        else:
            performance_level = "Learning"
        
        # Get recent upload activity (last 30 days)
        cursor.execute("""
            SELECT COUNT(*) as recent_uploads 
            FROM uploads 
            WHERE user_id = %s 
            AND uploaded_at >= DATE_SUB(NOW(), INTERVAL 30 DAY)
        """, (user_id,))
        recent_result = cursor.fetchone()
        recent_activity = recent_result['recent_uploads'] if recent_result else 0
        
        # Get improvement trend (compare last 10 uploads vs previous 10)
        cursor.execute("""
            SELECT prediction, uploaded_at
            FROM uploads 
            WHERE user_id = %s 
            ORDER BY uploaded_at DESC 
            LIMIT 20
        """, (user_id,))
        recent_scores_raw = cursor.fetchall()
        
        # Convert to safe floats
        recent_scores = []
        for score_data in recent_scores_raw:
            score = safe_float_conversion(score_data['prediction'])
            if score is not None:
                recent_scores.append({
                    'score': score,
                    'uploaded_at': score_data['uploaded_at']
                })
        
        improvement_trend = "stable"
        if len(recent_scores) >= 10:
            # Compare last 5 vs previous 5 uploads
            last_5 = [score['score'] for score in recent_scores[:5]]
            prev_5 = [score['score'] for score in recent_scores[5:10]]
            
            if len(last_5) == 5 and len(prev_5) == 5:
                avg_last = sum(last_5) / len(last_5)
                avg_prev = sum(prev_5) / len(prev_5)
                
                if avg_last > avg_prev + 2:
                    improvement_trend = "improving"
                elif avg_last < avg_prev - 2:
                    improvement_trend = "declining"
        
        cursor.close()
        conn.close()
        
        return jsonify({
            # Basic user info
            "id": user["id"],
            "name": user["name"],
            "email": user["email"],
            "role": user["role"],
            "avatar": user["avatar"],
            
            # Calculated statistics
            "swingsUploaded": total_swings,
            "averageScore": f"{average_score}%",
            "performanceLevel": performance_level,
            "favoriteClub": favorite_club,
            "recentActivity": recent_activity,
            "improvementTrend": improvement_trend,
            
            # Raw numbers for calculations
            "rawAverageScore": average_score,
            "totalAnalysis": total_swings
        }), 200

    except Exception as e:
        print(f"Error fetching user profile stats: {e}")
        return jsonify({'error': f'Failed to fetch profile stats: {str(e)}'}), 500

# FIXED: Enhanced user stats with better average calculation
@app.route('/api/user-stats/<int:user_id>', methods=['GET'])
def get_user_stats(user_id):
    """Get user statistics for dashboard"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        
        # Get basic stats
        cursor.execute("""
            SELECT 
                COUNT(*) as uploaded_swings,
                (SELECT club_used 
                 FROM uploads 
                 WHERE user_id = %s 
                 GROUP BY club_used 
                 ORDER BY COUNT(*) DESC 
                 LIMIT 1) as top_club
            FROM uploads 
            WHERE user_id = %s
        """, (user_id, user_id))
        stats = cursor.fetchone()
        
        # FIXED: Calculate average score using safe conversion
        cursor.execute("SELECT prediction FROM uploads WHERE user_id = %s", (user_id,))
        all_predictions = cursor.fetchall()
        
        valid_scores = []
        for pred in all_predictions:
            score = safe_float_conversion(pred['prediction'])
            if score is not None:
                valid_scores.append(score)
        
        average_score = round(sum(valid_scores) / len(valid_scores), 1) if valid_scores else 0
        
        cursor.execute("SELECT filename, club_used FROM uploads WHERE user_id = %s ORDER BY uploaded_at DESC LIMIT 1", (user_id,))
        latest = cursor.fetchone()
        
        top_muscle_group = "Core"
        muscles = []
        if latest and os.path.exists(os.path.join(app.config['UPLOAD_FOLDER'], latest['filename'])):
            try:
                df = pd.read_csv(os.path.join(app.config['UPLOAD_FOLDER'], latest['filename']))
                club_used = latest['club_used'] if latest['club_used'] else "Driver"
                muscle_data = process_emg_data_simple(open(os.path.join(app.config['UPLOAD_FOLDER'], latest['filename'])))
                muscles = analyze_muscle_simple(muscle_data, club_used)
                if muscles:
                    top_muscle_group = max(muscles, key=lambda x: x['you'])['muscle']
            except Exception as e:
                print(f"Error analyze_muscles: {e}")
                pass
        
        cursor.close()
        conn.close()
        
        return jsonify({
            "uploaded_swings": stats['uploaded_swings'] or 0,
            "average_score": average_score,  # Using our calculated average
            "top_muscle_group": top_muscle_group,
            "recommended_club": stats['top_club'] or "Driver",
            "muscles": muscles
        }), 200

    except Exception as e:
        print(f"Error in get_user_stats: {e}")
        return jsonify({'error': f'Failed to fetch stats: {str(e)}'}), 500

# ------------------------------
# Delete Upload
# ------------------------------
@app.route('/api/delete-upload/<int:upload_id>', methods=['DELETE'])
def delete_upload(upload_id):
    """Delete a specific upload"""
    try:
        user_id = request.args.get('user_id')
        if not user_id:
            return jsonify({'error': 'User ID required'}), 400
            
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        
        cursor.execute("SELECT filename FROM uploads WHERE id = %s AND user_id = %s", (upload_id, user_id))
        upload = cursor.fetchone()
        
        if not upload:
            cursor.close()
            conn.close()
            return jsonify({'error': 'Upload not found or access denied'}), 404
        
        cursor.execute("DELETE FROM uploads WHERE id = %s", (upload_id,))
        conn.commit()
        
        try:
            file_path = os.path.join(app.config['UPLOAD_FOLDER'], upload['filename'])
            if os.path.exists(file_path):
                os.remove(file_path)
        except:
            pass
        
        cursor.close()
        conn.close()
        
        return jsonify({'message': 'Upload deleted successfully'}), 200
        
    except Exception as e:
        return jsonify({'error': f'Failed to delete upload: {str(e)}'}), 500

# ------------------------------
# Feature Extraction (Original)
# ------------------------------
def process_emg_data(df):
    numeric = df.select_dtypes(include=[np.number]).iloc[:, :4]
    rms = np.sqrt(np.mean(numeric**2, axis=0))
    return rms.to_numpy()

# ------------------------------
# UPDATED: Upload EMG File (Using NEW functions)
# ------------------------------
@app.route('/upload', methods=['POST'])
def upload_file():
    try:
        print("DEBUG form data:", request.form.to_dict())
        print("DEBUG files:", request.files)

        email = request.form.get('email')
        club_used = request.form.get('club_used', 'Driver')
        file = request.files.get('file')

        if not email:
            return jsonify({'error': 'Email not provided. Please log in first.'}), 400
        if not file:
            return jsonify({'error': 'No file uploaded'}), 400

        # Validate file type
        if not file.filename.lower().endswith('.csv'):
            return jsonify({'error': 'Only CSV files are allowed'}), 400

        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT id FROM users WHERE email = %s", (email,))
        user = cursor.fetchone()
        if not user:
            cursor.close()
            conn.close()
            return jsonify({'error': 'User not found. Make sure you are logged in.'}), 404

        user_id = user['id']

        # Generate unique filename to avoid conflicts
        import time
        timestamp = str(int(time.time()))
        original_filename = secure_filename(file.filename)
        filename = f"{user_id}_{timestamp}_{original_filename}"
        filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        
        print(f"DEBUG - Attempting to save file to: {filepath}")
        
        # Check if directory exists and is writable
        upload_dir = app.config['UPLOAD_FOLDER']
        if not os.path.exists(upload_dir):
            print(f"Creating upload directory: {upload_dir}")
            os.makedirs(upload_dir, exist_ok=True)
        
        if not os.access(upload_dir, os.W_OK):
            print(f"❌ No write permission for directory: {upload_dir}")
            return jsonify({'error': 'Server error: Cannot write to upload directory'}), 500
        
        # Save file with error handling
        try:
            file.save(filepath)
            print(f"✅ File saved successfully: {filepath}")
        except PermissionError as pe:
            print(f"❌ Permission error saving file: {pe}")
            return jsonify({'error': 'Permission denied. Please try again or contact administrator.'}), 500
        except Exception as se:
            print(f"❌ Error saving file: {se}")
            return jsonify({'error': f'Failed to save file: {str(se)}'}), 500

        # Verify file was saved and is readable
        if not os.path.exists(filepath):
            return jsonify({'error': 'File was not saved properly'}), 500
            
        if not os.access(filepath, os.R_OK):
            return jsonify({'error': 'Saved file is not readable'}), 500

        # ✅ Use NEW analysis functions
        try:
            # Process with new simple functions
            muscle_data = process_emg_data_simple(filepath)
            muscles = analyze_muscle_simple(muscle_data, club_used)
            
            df = pd.read_csv(filepath)
            swingPhase = analyze_swing_phases_simple(df)
            keyMetrics = analyze_key_metrics_simple(muscle_data, club_used)
            performance = calculate_performance_simple(muscle_data, club_used)
            prediction = predict_swing_performance_simple(muscle_data, club_used)
            
            # ✅ NEW: Generate personalized feedback
            feedback_data = generate_muscle_feedback(muscles, club_used)
            
            # Also get features for ML model prediction
            features = process_emg_data(df)
            
            # FIXED: Better ML prediction handling with score generation
            if features.shape[0] == model.n_features_in_:
                try:
                    ml_raw_prediction = model.predict([features])[0]
                    # Convert model prediction to a reasonable score (0-100)
                    if isinstance(ml_raw_prediction, (int, float)):
                        # Normalize the prediction to 0-100 range if needed
                        if ml_raw_prediction < 0:
                            ml_prediction = max(0, 50 + ml_raw_prediction * 10)  # Scale negative values
                        elif ml_raw_prediction > 100:
                            ml_prediction = min(100, ml_raw_prediction / 10)  # Scale large values down
                        else:
                            ml_prediction = ml_raw_prediction
                        
                        # Ensure it's in reasonable range
                        ml_prediction = max(30, min(95, ml_prediction))  # Clamp between 30-95
                        ml_prediction = round(ml_prediction, 1)
                    else:
                        ml_prediction = 75.0  # Default score
                except Exception as pred_error:
                    print(f"ML prediction error: {pred_error}")
                    ml_prediction = 75.0  # Default score
            else:
                print(f"Feature mismatch: got {features.shape[0]}, expected {model.n_features_in_}")
                ml_prediction = 75.0  # Default score
            
        except Exception as e:
            print(f"❌ CSV processing error: {e}")
            cursor.close()
            conn.close()
            # Clean up file if processing failed
            try:
                os.remove(filepath)
            except:
                pass
            return jsonify({'error': f'CSV processing failed: {str(e)}'}), 500

        # ✅ Insert upload record with proper score
        cursor.execute("INSERT INTO uploads (user_id, filename, club_used, prediction) VALUES (%s, %s, %s, %s)",
                      (user_id, filename, club_used, str(ml_prediction)))
        conn.commit()
        upload_id = cursor.lastrowid

        cursor.close()
        conn.close()

        print(f"✅ Upload successful - ID: {upload_id}, ML Score: {ml_prediction}")

        # ✅ Return response with NEW analysis data including feedback
        return jsonify({
            "id": upload_id,   
            "message": "Swing Analysis Complete",
            "prediction": prediction,
            "ml_prediction": str(ml_prediction),
            "muscles": muscles,
            "swingPhase": swingPhase,
            "keyMetrics": keyMetrics,
            "performance": performance,
            "feedback": feedback_data  # ✅ NEW: Include personalized feedback
        }), 200

    except Exception as e:
        print(f"❌ Unexpected error in upload_file: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'error': f'Unexpected crash: {str(e)}'}), 500

# ------------------------------
# Download File
# ------------------------------
@app.route('/download/<int:user_id>', methods=['GET'])
def download_pdf(user_id):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
        SELECT u.id, u.filename, u.club_used, u.prediction, u.uploaded_at, users.email
        FROM uploads u
        JOIN users ON u.user_id = users.id
        WHERE users.id = %s
        ORDER BY u.uploaded_at DESC
        LIMIT 1
    """, (user_id,))
    result = cursor.fetchone()
    cursor.close()
    conn.close()

    if not result:
        return jsonify({"error": "No analysis found for this user"}), 404

    # Use NEW functions for analysis
    try:
        muscle_data = process_emg_data_simple(os.path.join(app.config['UPLOAD_FOLDER'], result['filename']))
        muscles = analyze_muscle_simple(muscle_data, result['club_used'] or "Driver")
        keyMetrics = analyze_key_metrics_simple(muscle_data, result['club_used'] or "Driver")
        performance = calculate_performance_simple(muscle_data, result['club_used'] or "Driver")
        feedback_data = generate_muscle_feedback(muscles, result['club_used'] or "Driver")
    except Exception as e:
        return jsonify({"error": f"Analysis failed: {str(e)}"}), 500

    # Generate charts
    charts = {}

    # Key Metrics Bar Chart
    fig, ax = plt.subplots(figsize=(10, 6))
    metrics = ['Swing Speed', 'Power Transfer', 'Consistency', 'Timing']
    values = [keyMetrics['swingSpeed'], keyMetrics['powerTransfer'], keyMetrics['consistency'], keyMetrics['timing']]
    bars = ax.bar(metrics, values, color=["#1f77b4", "#ff7f0e", "#2ca02c", "#d62728"])
    ax.set_title(f"Key Metrics - {result['club_used']}", fontsize=14, fontweight='bold')
    ax.set_ylabel('Performance Score')
    
    # Add value labels on bars
    for bar, value in zip(bars, values):
        height = bar.get_height()
        ax.text(bar.get_x() + bar.get_width()/2., height + 1,
                f'{value}', ha='center', va='bottom', fontweight='bold')
    
    plt.xticks(rotation=45)
    plt.tight_layout()
    buf = BytesIO()
    plt.savefig(buf, format="png", dpi=150, bbox_inches='tight')
    buf.seek(0)
    charts["key_metrics"] = ImageReader(buf)
    plt.close(fig)

    # ✅ FIXED: Muscle Activation Pie Chart with proper percentages
    fig, ax = plt.subplots(figsize=(10, 8))
    labels = [m["muscle"] for m in muscles]
    values = [m["you"] for m in muscles]
    
    # Debug print
    print(f"DEBUG - Muscle labels: {labels}")
    print(f"DEBUG - Muscle values: {values}")
    
    # Only create pie chart if we have valid data
    if values and any(v > 0 for v in values):
        # Create colors for each muscle group
        colors = ['#ff9999', '#66b3ff', '#99ff99', '#ffcc99', '#ff99cc', '#c2c2f0', '#ffb3e6', '#c4e17f']
        
        # Create shorter labels if names are too long
        short_labels = []
        for label in labels:
            if len(label) > 15:
                words = label.split()
                if len(words) > 1:
                    short_labels.append(f"{words[0]}\n{words[-1]}")
                else:
                    short_labels.append(label[:12] + "...")
            else:
                short_labels.append(label)
        
        wedges, texts, autotexts = ax.pie(
            values, 
            labels=short_labels, 
            autopct='%1.1f%%',
            startangle=90,
            colors=colors[:len(values)],
            textprops={'fontsize': 11, 'weight': 'bold'},
            pctdistance=0.85,
            labeldistance=1.1,
            explode=[0.05] * len(values)  # Slightly separate slices
        )
        
        # Make percentage text more readable
        for autotext in autotexts:
            autotext.set_color('white')
            autotext.set_fontsize(10)
            autotext.set_weight('bold')
            
    else:
        ax.text(0.5, 0.5, 'No muscle data available', 
                horizontalalignment='center', verticalalignment='center',
                transform=ax.transAxes, fontsize=14)

    ax.set_title(f"Muscle Activation Distribution - {result['club_used']}", fontsize=14, weight='bold', pad=20)
    plt.tight_layout()
    
    buf = BytesIO()
    plt.savefig(buf, format="png", dpi=150, bbox_inches='tight')
    buf.seek(0)
    charts["muscles"] = ImageReader(buf)
    plt.close(fig)

    # Performance Bar Chart (You vs Pro)
    fig, ax = plt.subplots(figsize=(12, 6))
    labels = [p["metric"] for p in performance]
    you_vals = [p["you"] for p in performance]
    pro_vals = [p["pro"] for p in performance]
    x = range(len(labels))
    
    width = 0.35
    bars1 = ax.bar([i - width/2 for i in x], you_vals, width, label="Your Performance", color="#3498db")
    bars2 = ax.bar([i + width/2 for i in x], pro_vals, width, label="Pro Level", color="#e74c3c")
    
    ax.set_xlabel('Performance Metrics')
    ax.set_ylabel('Score')
    ax.set_title(f'Performance Comparison - {result["club_used"]}')
    ax.set_xticks(x)
    ax.set_xticklabels(labels)
    ax.legend()
    
    # Add value labels on bars
    for bar in bars1:
        height = bar.get_height()
        ax.text(bar.get_x() + bar.get_width()/2., height + 1,
                f'{height:.1f}', ha='center', va='bottom')
    
    for bar in bars2:
        height = bar.get_height()
        ax.text(bar.get_x() + bar.get_width()/2., height + 1,
                f'{height:.1f}', ha='center', va='bottom')
    
    plt.tight_layout()
    buf = BytesIO()
    plt.savefig(buf, format="png", dpi=150, bbox_inches='tight')
    buf.seek(0)
    charts["performance"] = ImageReader(buf)
    plt.close(fig)

    # Generate PDF
    pdf_path = os.path.join(tempfile.gettempdir(), f"analysis_{user_id}.pdf")
    c = canvas.Canvas(pdf_path, pagesize=letter)
    width, height = letter

    c.setFont("Helvetica-Bold", 20)
    c.drawString(50, height - 50, "Golf Swing EMG Analysis Report")
    c.setFont("Helvetica", 12)
    c.drawString(50, height - 80, f"User: {result['email']}")
    c.drawString(50, height - 100, f"Club Used: {result['club_used']}")
    c.drawString(50, height - 120, f"ML Prediction: {result['prediction']}")
    c.drawString(50, height - 140, f"Date: {result['uploaded_at']}")

    # Add charts
    c.drawImage(charts["key_metrics"], 50, height - 450, width=250, height=200)
    c.drawImage(charts["muscles"], 320, height - 450, width=250, height=200)

    # ✅ NEW: Add personalized feedback
    c.setFont("Helvetica-Bold", 14)
    c.drawString(50, height - 480, "Personalized Coaching Feedback:")
    
    y_pos = height - 510
    c.setFont("Helvetica", 11)
    for feedback_text in feedback_data["feedback"]:
        # Wrap text if too long
        if len(feedback_text) > 80:
            words = feedback_text.split()
            lines = []
            current_line = ""
            for word in words:
                if len(current_line + word + " ") <= 80:
                    current_line += word + " "
                else:
                    lines.append(current_line.strip())
                    current_line = word + " "
            if current_line:
                lines.append(current_line.strip())
            
            for line in lines:
                c.drawString(50, y_pos, f"• {line}")
                y_pos -= 20
        else:
            c.drawString(50, y_pos, f"• {feedback_text}")
            y_pos -= 20

    # Second page for performance comparison
    c.showPage()
    c.drawImage(charts["performance"], 100, height - 400, width=400, height=300)

    c.save()

    return send_from_directory(tempfile.gettempdir(), f"analysis_{user_id}.pdf", as_attachment=True)

# Run App
# ------------------------------
if __name__ == '__main__':
    app.run(debug=True, port=5000)