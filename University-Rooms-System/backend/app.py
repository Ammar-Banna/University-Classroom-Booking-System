from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS
import sqlite3
import os
from datetime import datetime, timedelta

app = Flask(__name__, static_folder='../frontend', static_url_path='/')

origins = ["http://localhost:5000", "http://127.0.0.1:5000", "http://localhost:5500", "http://127.0.0.1:5500"]
CORS(app, resources={r"/api/*": {"origins": origins}})

DATABASE_URL = 'database.db'

def get_db_connection():
    conn = sqlite3.connect(DATABASE_URL)
    conn.row_factory = sqlite3.Row
    return conn

# =============================================
# --- 1. API Endpoints (للتواصل مع البيانات) ---
# =============================================

@app.route('/api/halls')
def get_halls():
    """ يجلب قائمة القاعات فقط (لصفحة rooms.html) """
    conn = get_db_connection()
    all_halls_query = conn.execute("SELECT id, capacity, corridor, floor FROM halls").fetchall()
    conn.close()
    
    halls_data = {}
    for hall in all_halls_query:
        hall_id_str = str(hall['id'])
        halls_data[hall_id_str] = dict(hall)
        
    response = jsonify(halls_data)
    response.headers['Cache-Control'] = 'no-store'
    return response

@app.route('/api/schedule/<string:hall_id>')
def get_hall_schedule(hall_id):
    """
    API محدث: يجلب جدول قاعة واحدة مع تفاصيل صاحب الحجز.
    """
    try:
        week_offset = int(request.args.get('week_offset', 0))
    except ValueError:
        week_offset = 0

    today = datetime.now()
    start_of_current_week = today - timedelta(days=(today.weekday() + 1) % 7)
    target_week_start = start_of_current_week + timedelta(weeks=week_offset)
    target_week_end = target_week_start + timedelta(days=6)

    date_start_str = target_week_start.strftime('%Y-%m-%d')
    date_end_str = target_week_end.strftime('%Y-%m-%d')

    conn = get_db_connection()

    query = """
        SELECT 
            b.id as booking_id, 
            b.date, b.start_time, b.end_time,
            u.id as user_id, u.name as user_name
        FROM bookings b
        JOIN Users u ON b.user_id = u.id
        WHERE b.hall_id = ? AND b.date >= ? AND b.date <= ?
    """
    bookings_query = conn.execute(query, (hall_id, date_start_str, date_end_str)).fetchall()
    conn.close()

    days_of_week = ['الأحد', 'الإثنين', 'الثلاثاء', 'الأربعاء', 'الخميس']

    schedule = {day: {} for day in days_of_week}
    day_map_from_python = {0: 'الإثنين', 1: 'الثلاثاء', 2: 'الأربعاء', 3: 'الخميس', 4: 'الجمعة', 5: 'السبت', 6: 'الأحد'}

    for booking in bookings_query:
        try:
            booking_date_obj = datetime.strptime(booking['date'], '%Y-%m-%d')
            day_name = day_map_from_python.get(booking_date_obj.weekday())
            
            if day_name in schedule:
                start_time = booking['start_time']
                end_time = booking['end_time']
                if end_time == '13:00':
                    end_time = '01:00'
                
                time_slot = f"{start_time}-{end_time}"
                
                schedule[day_name][time_slot] = {
                    "booking_id": booking['booking_id'],
                    "user_id": booking['user_id'],
                    "user_name": booking['user_name']
                }
        except Exception as e:
            print(f"Warning: Could not process booking. Error: {e}, Data: {dict(booking)}")

    return jsonify(schedule)


@app.route('/api/login', methods=['POST'])
def login():
    data = request.get_json()
    email = data.get('email')
    password = data.get('password')
    if not email or not password:
        return jsonify({"error": "الرجاء إدخال البريد الإلكتروني وكلمة المرور"}), 400
    conn = get_db_connection()
    user = conn.execute('SELECT * FROM Users WHERE email = ?', (email,)).fetchone()
    conn.close()
    if user and user['password'] == password:
        user_data = dict(user)
        del user_data['password']
        return jsonify(user_data)
    else:
        return jsonify({"error": "البريد الإلكتروني أو كلمة المرور غير صحيحة"}), 401

@app.route('/api/bookings', methods=['POST'])
def add_booking():
    details = request.get_json()
    hall_id = details.get('hallId')
    user_id = details.get('userId')
    purpose = details.get('purpose')
    day_name = details.get('day')
    time_slot = details.get('time')
    week_offset = int(details.get('week', 0))
    duration = int(details.get('duration', 1))

    if not all([hall_id, user_id, purpose, day_name, time_slot]):
        return jsonify({"error": "بيانات الحجز ناقصة"}), 400

    today = datetime.now()
    start_of_current_week = today - timedelta(days=(today.weekday() + 1) % 7)
    target_week_start = start_of_current_week + timedelta(weeks=week_offset)
    days_map_to_int = {'الأحد': 0, 'الإثنين': 1, 'الثلاثاء': 2, 'الأربعاء': 3, 'الخميس': 4}
    target_day_offset = days_map_to_int.get(day_name, 0)
    booking_date_obj = target_week_start + timedelta(days=target_day_offset)
    booking_date_str = booking_date_obj.strftime('%Y-%m-%d')
    
    start_hour = int(time_slot.split(':')[0])
    
    conn = get_db_connection()
    cursor = conn.cursor()

    try:
        for i in range(duration):
            hour = start_hour + i
            current_start_time = f"{hour:02d}:00"
            end_time_hour = hour + 1
            current_end_time = f"{end_time_hour:02d}:00"
            
            if hour == 12: current_end_time = "13:00"

            query = "SELECT id FROM bookings WHERE hall_id = ? AND date = ? AND start_time = ?"
            existing = cursor.execute(query, (hall_id, booking_date_str, current_start_time)).fetchone()

            if existing:
                conn.close()
                return jsonify({"error": f"الوقت {current_start_time} في تاريخ {booking_date_str} محجوز بالفعل"}), 409

            sql = "INSERT INTO bookings (hall_id, user_id, date, start_time, end_time, purpose, status) VALUES (?, ?, ?, ?, ?, ?, ?)"
            cursor.execute(sql, [hall_id, user_id, booking_date_str, current_start_time, current_end_time, purpose, 'approved'])

        conn.commit()
        last_id = cursor.lastrowid
        conn.close()
        return jsonify({"message": "success", "bookingId": last_id}), 201
    except sqlite3.Error as e:
        conn.rollback()
        conn.close()
        return jsonify({"error": str(e)}), 400

# --- API جديد لإلغاء الحجز ---
@app.route('/api/bookings/<int:booking_id>', methods=['DELETE'])
def delete_booking(booking_id):
    """ API لإلغاء حجز معين """
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("DELETE FROM bookings WHERE id = ?", (booking_id,))
        conn.commit()
        conn.close()
        if cursor.rowcount > 0:
            return jsonify({"message": "Booking deleted successfully"}), 200
        else:
            return jsonify({"error": "Booking not found"}), 404
    except sqlite3.Error as e:
        conn.rollback()
        conn.close()
        return jsonify({"error": str(e)}), 400


# =============================================
# --- 2. Serving Frontend (لعرض الصفحات) ---
# =============================================
@app.route('/')
def serve_index():
    return send_from_directory(app.static_folder, 'index.html')

@app.route('/<path:path>')
def serve_static_files(path):
    full_path = os.path.join(app.static_folder, path)
    if os.path.isdir(full_path):
        return send_from_directory(app.static_folder, 'index.html')
    return send_from_directory(app.static_folder, path)

if __name__ == '__main__':
    app.run(debug=True)