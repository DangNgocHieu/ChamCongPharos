from flask import Flask, jsonify, request
from flask_cors import CORS
from zk import ZK
from datetime import timedelta, datetime
import uuid
import smtplib
from email.mime.text import MIMEText
from collections import defaultdict
from flask_jwt_extended import (
    JWTManager, create_access_token,
    jwt_required, get_jwt_identity, set_access_cookies, unset_jwt_cookies
)
import os

app = Flask(__name__)
CORS(app, resources={r"/*": {"origins": "http://172.16.12.70:3000"}}, supports_credentials=True)

DEVICE_IP = '172.16.12.234'
DEVICE_PORT = 4370
# Config JWT
app.config["JWT_SECRET_KEY"] = "super-secret-key"  # đổi key thật
app.config["JWT_TOKEN_LOCATION"] = ["cookies"]
app.config["JWT_ACCESS_COOKIE_PATH"] = "/"
app.config["JWT_COOKIE_CSRF_PROTECT"] = False
app.config["JWT_ACCESS_TOKEN_EXPIRES"] = timedelta(hours=8)
# ==== HARD CODED MAIL SETTINGS ====
MAIL_SERVER = "smtp.gmail.com"
MAIL_PORT = 465
MAIL_USE_SSL = True
MAIL_USERNAME = "dang.ngochieu273@gmail.com"      # <-- Gmail gửi
MAIL_PASSWORD = "korc nycq txzw ztxr"         # <-- App Password (không phải mật khẩu thường)
MAIL_DEFAULT_SENDER = "your-email@gmail.com"
MAIL_MANAGER = "dang.ngochieu273@gmail.com"
jwt = JWTManager(app)

SMTP_SERVER = "smtp.gmail.com"
SMTP_PORT = 465
SMTP_USER = "dang.ngochieu273@gmail.com"
SMTP_PASS = "korc nycq txzw ztxr"

def get_connection():
    """Helper để connect tới máy chấm công"""
    zk = ZK(DEVICE_IP, port=DEVICE_PORT, timeout=10, password=0, force_udp=False, ommit_ping=False)
    conn = zk.connect()
    conn.disable_device()
    return conn




@app.route("/login", methods=["POST"])
def login():
    data = request.json
    username = data.get("username")
    password = data.get("password")

    if username == "hieudn" and password == "123456":
        access_token = create_access_token(identity=username)
        resp = jsonify({"success": True, "msg": "Login successful"})
        set_access_cookies(resp, access_token)  # Lưu token vào HttpOnly Cookie
        return resp, 200
    else:
        return jsonify({"success": False, "message": "Invalid credentials"}), 401


@app.route("/logout", methods=["POST"])
def logout():
    resp = jsonify({"msg": "Logout successful"})
    unset_jwt_cookies(resp)  # Xóa cookie token
    return resp, 200


@app.route("/me", methods=["GET"])
@jwt_required()
def me():
    """Lấy thông tin user đang login"""
    current_user = get_jwt_identity()
    return jsonify({"logged_in_as": current_user}), 200

@app.route("/logs", methods=["GET"])
def get_logs():
    """Lấy 50 bản ghi gần nhất theo định dạng check-in/check-out"""
    conn = None
    try:
        conn = get_connection()
        users = conn.get_users()
        user_map = {u.user_id: u.name for u in users}

        attendance = conn.get_attendance() or []

        # Lấy 50 bản ghi cuối
        recent_att = attendance[-50:]

        # Nhóm theo user_id
        user_logs = defaultdict(list)
        for att in recent_att:
            user_logs[att.user_id].append(att)

        data = []
        for user_id, logs in user_logs.items():
            # Sắp xếp theo thời gian
            logs = sorted(logs, key=lambda x: x.timestamp)
            # Nhóm theo ngày
            daily_logs = defaultdict(list)
            for att in logs:
                day = att.timestamp.date()
                daily_logs[day].append(att)

            for day, day_logs in daily_logs.items():
                data.append({
                    "user_id": user_id,
                    "name": user_map.get(user_id, "Unknown"),
                    "date": day.strftime("%Y-%m-%d"),
                    "check_in": day_logs[0].timestamp.strftime("%Y-%m-%d %H:%M:%S"),
                    "check_out": day_logs[-1].timestamp.strftime("%Y-%m-%d %H:%M:%S"),
                    "entries": [
                        {
                            "time": l.timestamp.strftime("%Y-%m-%d %H:%M:%S"),
                            "status": l.status
                        } for l in day_logs
                    ]
                })

        return jsonify(data)

    except Exception as e:
        return jsonify({"error": str(e)})
    finally:
        if conn:
            conn.enable_device()
            conn.disconnect()


@app.route("/logs/month", methods=["GET"])
def get_logs_by_month():
    """
    Lấy dữ liệu full theo tháng trong năm 2025
    query params: month (1-12)
    """
    month = int(request.args.get("month", 1))
    conn = None
    try:
        conn = get_connection()
        users = conn.get_users()
        user_map = {u.user_id: u.name for u in users}

        attendance = conn.get_attendance() or []

        # Lọc theo tháng và năm
        month_att = [att for att in attendance if att.timestamp.year == 2025 and att.timestamp.month == month]

        # Nhóm theo user
        user_logs = defaultdict(list)
        for att in month_att:
            user_logs[att.user_id].append(att)

        data = []
        for user_id, logs in user_logs.items():
            logs = sorted(logs, key=lambda x: x.timestamp)
            # Nhóm theo ngày
            daily_logs = defaultdict(list)
            for att in logs:
                day = att.timestamp.date()
                daily_logs[day].append(att)

            for day, day_logs in daily_logs.items():
                data.append({
                    "user_id": user_id,
                    "name": user_map.get(user_id, "Unknown"),
                    "date": day.strftime("%Y-%m-%d"),
                    "check_in": day_logs[0].timestamp.strftime("%Y-%m-%d %H:%M:%S"),
                    "check_out": day_logs[-1].timestamp.strftime("%Y-%m-%d %H:%M:%S"),
                    "entries": [
                        {
                            "time": l.timestamp.strftime("%Y-%m-%d %H:%M:%S"),
                            "status": l.status
                        } for l in day_logs
                    ]
                })

        return jsonify(data)

    except Exception as e:
        return jsonify({"error": str(e)})
    finally:
        if conn:
            conn.enable_device()
            conn.disconnect()



@app.route("/logs/user/<user_id>", methods=["GET"])
def get_logs_by_user(user_id):
    """
    Lấy full dữ liệu của một user bất kỳ
    Ví dụ: /logs/user/123
    """
    conn = None
    try:
        conn = get_connection()
        users = conn.get_users()
        user_map = {u.user_id: u.name for u in users}

        attendance = conn.get_attendance() or []

        user_att = sorted(
            [att for att in attendance if str(att.user_id) == str(user_id)],
            key=lambda x: x.timestamp
        )

        # Nhóm theo ngày
        daily_logs = defaultdict(list)
        for att in user_att:
            day = att.timestamp.date()
            daily_logs[day].append(att)

        data = []
        for day, logs in daily_logs.items():
            if logs:
                data.append({
                    "user_id": user_id,
                    "name": user_map.get(user_id, "Unknown"),
                    "date": day.strftime("%Y-%m-%d"),
                    "check_in": logs[0].timestamp.strftime("%Y-%m-%d %H:%M:%S"),
                    "check_out": logs[-1].timestamp.strftime("%Y-%m-%d %H:%M:%S"),
                    "entries": [
                        {
                            "time": l.timestamp.strftime("%Y-%m-%d %H:%M:%S"),
                            "status": l.status
                        } for l in logs
                    ]
                })

        return jsonify(data)

    except Exception as e:
        return jsonify({"error": str(e)})
    finally:
        if conn:
            conn.enable_device()
            conn.disconnect()

@app.route("/logs/user/<user_id>/month", methods=["GET"])
def get_logs_by_user_and_month(user_id):
    """
    Lấy full dữ liệu của một user theo tháng bất kỳ
    Query param: month (1-12)
    Ví dụ: /logs/user/123/month?month=5
    """
    month = int(request.args.get("month", 1))
    conn = None
    try:
        conn = get_connection()
        users = conn.get_users()
        user_map = {u.user_id: u.name for u in users}

        attendance = conn.get_attendance() or []

        # Lọc theo user + tháng + năm 2025
        filtered_att = [
            att for att in attendance
            if str(att.user_id) == str(user_id) and att.timestamp.year == 2025 and att.timestamp.month == month
        ]

        # Nhóm theo ngày
        daily_logs = defaultdict(list)
        for att in filtered_att:
            day = att.timestamp.date()
            daily_logs[day].append(att)

        data = []
        for day, logs in daily_logs.items():
            if logs:
                data.append({
                    "user_id": user_id,
                    "name": user_map.get(user_id, "Unknown"),
                    "date": day.strftime("%Y-%m-%d"),
                    "check_in": logs[0].timestamp.strftime("%Y-%m-%d %H:%M:%S"),
                    "check_out": logs[-1].timestamp.strftime("%Y-%m-%d %H:%M:%S"),
                    "entries": [
                        {
                            "time": l.timestamp.strftime("%Y-%m-%d %H:%M:%S"),
                            "status": l.status
                        } for l in logs
                    ]
                })

        return jsonify(data)

    except Exception as e:
        return jsonify({"error": str(e)})
    finally:
        if conn:
            conn.enable_device()
            conn.disconnect()

@app.route("/users", methods=["GET"])
def get_users():
    """
    Lấy danh sách toàn bộ nhân viên (user_id + name)
    """
    conn = None
    try:
        conn = get_connection()
        users = conn.get_users() or []

        data = [
            {
                "user_id": u.user_id,
                "name": u.name
            }
            for u in users
        ]

        return jsonify(data), 200

    except Exception as e:
        return jsonify({"error": str(e)}), 500
    finally:
        if conn:
            conn.enable_device()
            conn.disconnect()

def send_email(to, subject, html):
    msg = MIMEText(html, "html")
    msg["Subject"] = subject
    msg["From"] = SMTP_USER
    msg["To"] = to

    with smtplib.SMTP_SSL(SMTP_SERVER, SMTP_PORT) as server:
        server.login(SMTP_USER, SMTP_PASS)
        server.send_message(msg)

leave_requests = {}

@app.route("/leave-request", methods=["POST"])
def leave_request():
    data = request.json
    employee = data.get("employee")
    email = data.get("email")
    from_date = data.get("fromDate")
    to_date = data.get("toDate")
    reason = data.get("reason")
    email_manager = data.get("emailManager")
    type = data.get("type")

    if not employee or not email:
        return jsonify({"success": False, "message": "Thiếu employee hoặc email"}), 400

    req_id = str(uuid.uuid4())
    leave_requests[req_id] = {
        "id": req_id,
        "employee": employee,
        "email": email,
        "from_date": from_date,
        "to_date": to_date,
        "reason": reason,
        "status": "pending",
        "created_at": datetime.now().isoformat(),
        "email_manager": email_manager,   # lưu lại email manager
        "type": type
    }

    approve_url = f"http://172.16.12.70:5000/leave-request/{req_id}/approve"
    reject_url = f"http://172.16.12.70:5000/leave-request/{req_id}/reject"

    html = f"""
    <h3>📩 Yêu cầu xin {type}</h3>
    <p><b>Nhân viên:</b> {employee} ({email})</p>
    <p><b>Từ:</b> {from_date}</p>
    <p><b>Đến:</b> {to_date}</p>
    <p><b>Lý do:</b> {reason}</p>
    <br>
    <a href="{approve_url}" style="padding:10px 20px;background:#28a745;color:white;text-decoration:none;border-radius:5px;">✅ Duyệt</a>
    <a href="{reject_url}" style="padding:10px 20px;background:#dc3545;color:white;text-decoration:none;border-radius:5px;margin-left:10px;">❌ Từ chối</a>
    """

    # gửi cho quản lý cố định
    send_email(email_manager, f"Yêu cầu xin {type}", html)
    return jsonify({"success": True, "message": "Đã gửi mail cho quản lý"})

@app.route("/leave-request/<req_id>/approve", methods=["GET"])
def approve_leave(req_id):
    req = leave_requests.get(req_id)
    if not req:
        return "Không tìm thấy yêu cầu", 404

    if req["status"] != "pending":
        return f"Yêu cầu này đã được {req['status']} trước đó.", 400

    # cập nhật trạng thái
    req["status"] = "approved"

    # gửi mail cho nhân viên
    html = f"""
    <h3>✅ Yêu cầu xin {req['type']} đã được duyệt</h3>
    <p><b>Người duyệt:</b> {req['email_manager']}</p>
    <p><b>Nhân viên:</b> {req['employee']} ({req['email']})</p>
    <p><b>Từ:</b> {req['from_date']}</p>
    <p><b>Đến:</b> {req['to_date']}</p>
    <p><b>Lý do:</b> {req['reason']}</p>
    <br>
    <p style="color:green;font-weight:bold;">Trạng thái: ĐÃ DUYỆT</p>
    """
    send_email(req["email"], f"Kết quả đơn {req['type']}", html)

    return f"Đơn {req['type']} đã được duyệt và gửi mail thông báo cho nhân viên."


@app.route("/leave-request/<req_id>/reject", methods=["GET"])
def reject_leave(req_id):
    req = leave_requests.get(req_id)
    if not req:
        return "Không tìm thấy yêu cầu", 404

    if req["status"] != "pending":
        return f"Yêu cầu này đã được {req['status']} trước đó.", 400

    # cập nhật trạng thái
    req["status"] = "rejected"

    # gửi mail cho nhân viên
    html = f"""
    <h3>❌ Yêu cầu xin {req['type']} đã bị từ chối</h3>
    <p><b>Người duyệt:</b> {req['email_manager']}</p>
    <p><b>Nhân viên:</b> {req['employee']} ({req['email']})</p>
    <p><b>Từ:</b> {req['from_date']}</p>
    <p><b>Đến:</b> {req['to_date']}</p>
    <p><b>Lý do:</b> {req['reason']}</p>
    <br>
    <p style="color:red;font-weight:bold;">Trạng thái: TỪ CHỐI</p>
    """
    send_email(req["email"], f"Kết quả đơn {req['type']}", html)

    return f"Đơn {req['type']} đã bị từ chối và gửi mail thông báo cho nhân viên."
if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
