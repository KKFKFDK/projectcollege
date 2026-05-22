from flask import Flask, render_template, request, redirect, url_for, session, flash, abort, jsonify
import pymysql
import hashlib
import os
import requests
import json
from functools import wraps
from other.config import (
    DB_HOST,
    DB_USER,
    DB_PASSWORD,
    DB_NAME
)
from other.validator import Validator

app = Flask(__name__)
app.secret_key = os.urandom(24)

BLOCK_FILE_PATH = os.path.join(os.path.dirname(__file__), 'other', 'block.json')
DISCORD_WEBHOOK_URL = "https://discord.com/api/webhooks/1507041383276347523/k2uNABO-HX09ZDa6rmQJsZk5clpszQV-on_9pSBANMwW3uCZ-Kt_Ujvg-OZIa4vRMbAS"

def load_blocked_users():
    try:
        if os.path.exists(BLOCK_FILE_PATH):
            with open(BLOCK_FILE_PATH, 'r', encoding='utf-8') as f:
                data = json.load(f)
                if isinstance(data, dict) and 'blocked_users' in data:
                    return set(data['blocked_users'])
                elif isinstance(data, list):
                    return set(data)
                else:
                    return set()
        else:
            os.makedirs(os.path.dirname(BLOCK_FILE_PATH), exist_ok=True)
            with open(BLOCK_FILE_PATH, 'w', encoding='utf-8') as f:
                json.dump({"blocked_users": []}, f, ensure_ascii=False, indent=2)
            return set()
    except Exception as e:
        print(f"Ошибка при загрузке файла блокировок: {e}")
        return set()


def is_user_blocked(user_id):
    blocked_users = load_blocked_users()
    return user_id in blocked_users


def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if "user_id" not in session:
            flash("Пожалуйста, войдите в систему")
            return redirect(url_for("login_page"))

        if is_user_blocked(session["user_id"]):
            session.clear()
            flash("Ваш аккаунт был заблокирован. Обратитесь к администратору")
            return redirect(url_for("login_page"))

        return f(*args, **kwargs)

    return decorated_function


def get_connection():
    return pymysql.connect(
        host=DB_HOST,
        user=DB_USER,
        password=DB_PASSWORD,
        database=DB_NAME,
        charset="utf8mb4",
        cursorclass=pymysql.cursors.DictCursor
    )


def init_users_table():
    connection = get_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    login VARCHAR(100) UNIQUE NOT NULL,
                    password_hash VARCHAR(255) NOT NULL,
                    coins INT DEFAULT 0,
                    prefix VARCHAR(50) DEFAULT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    last_login TIMESTAMP NULL
                )
            """)
            connection.commit()
    finally:
        connection.close()

def init_notifications_table():
    connection = get_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS notifications (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    user_id INT NOT NULL,
                    support_request_id INT,
                    title VARCHAR(255) NOT NULL,
                    message TEXT NOT NULL,
                    type VARCHAR(50) DEFAULT 'info',
                    is_read BOOLEAN DEFAULT FALSE,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                )
            """)
            connection.commit()
    finally:
        connection.close()

def init_rules_table():
    connection = get_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS rules (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    title VARCHAR(255) NOT NULL,
                    content TEXT NOT NULL,
                    order_num INT DEFAULT 0,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            connection.commit()
    finally:
        connection.close()


def init_purchases_table():
    connection = get_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS purchases (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    user_id INT NOT NULL,
                    item_name VARCHAR(100) NOT NULL,
                    price INT NOT NULL,
                    purchased_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                )
            """)
            connection.commit()
    finally:
        connection.close()


def hash_password(password):
    return hashlib.sha256(password.encode()).hexdigest()


SHOP_ITEMS = [
    {"id": 1, "name": "Префикс [VIP]", "description": "Эксклюзивный VIP статус", "price": 100, "prefix": "[VIP]"},
    {"id": 2, "name": "Префикс [PRO]", "description": "Профессиональный статус", "price": 250, "prefix": "[PRO]"},
    {"id": 3, "name": "Префикс [LEGEND]", "description": "Легендарный статус", "price": 500, "prefix": "[LEGEND]"},
    {"id": 4, "name": "Префикс [GOD]", "description": "Божественный статус", "price": 1000, "prefix": "[GOD]"},
    {"id": 5, "name": "100 монет", "description": "Бонус 100 монет", "price": 50, "coins": 100},
    {"id": 6, "name": "500 монет", "description": "Бонус 500 монет", "price": 200, "coins": 500}
]


@app.route("/login", methods=["GET", "POST"])
def login_page():
    init_users_table()

    if request.method == "POST":
        login = request.form.get("login", "").strip()
        password = request.form.get("password", "")

        is_valid, errors = Validator.validate_login_data(login, password)

        if not is_valid:
            for error in errors:
                flash(error)
            return render_template("login.html")

        password_hash = hash_password(password)

        connection = get_connection()
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT * FROM users WHERE login = %s AND password_hash = %s",
                    (login, password_hash)
                )
                user = cursor.fetchone()

                if user:
                    if is_user_blocked(user["id"]):
                        flash("Ваш аккаунт заблокирован. Обратитесь к администратору.")
                        return render_template("login.html")

                    cursor.execute(
                        "UPDATE users SET last_login = CURRENT_TIMESTAMP WHERE id = %s",
                        (user["id"],)
                    )
                    connection.commit()

                    session["user_id"] = user["id"]
                    session["user_login"] = user["login"]
                    flash(f"Добро пожаловать, {login}!")
                    return redirect(url_for("profile_page"))
                else:
                    flash("Неверный логин или пароль")
        finally:
            connection.close()

    return render_template("login.html")


@app.route("/register", methods=["GET", "POST"])
def register_page():
    init_users_table()

    if request.method == "POST":
        login = request.form.get("login", "").strip()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        is_valid, errors = Validator.validate_registration_data(login, password, confirm_password)

        if not is_valid:
            for error in errors:
                flash(error)
            return render_template("register.html")

        password_hash = hash_password(password)

        connection = get_connection()
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT id FROM users WHERE login = %s", (login,))
                if cursor.fetchone():
                    flash("Пользователь с таким логином уже существует")
                    return render_template("register.html")

                cursor.execute(
                    "INSERT INTO users (login, password_hash, coins) VALUES (%s, %s, 100)",
                    (login, password_hash)
                )
                connection.commit()
                flash("Регистрация успешна! Теперь вы можете войти.")
                return redirect(url_for("login_page"))
        except Exception as e:
            flash(f"Ошибка при регистрации: {str(e)}")
            return render_template("register.html")
        finally:
            connection.close()

    return render_template("register.html")


@app.route("/profile")
@login_required
def profile_page():
    connection = get_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT id, login, coins, prefix, created_at, last_login FROM users WHERE id = %s",
                (session["user_id"],)
            )
            user = cursor.fetchone()

            cursor.execute("""
                SELECT item_name, price, purchased_at 
                FROM purchases 
                WHERE user_id = %s 
                ORDER BY purchased_at DESC 
                LIMIT 10
            """, (session["user_id"],))
            purchase_history = cursor.fetchall()
    finally:
        connection.close()

    return render_template("profile.html",
                           user=user,
                           purchase_history=purchase_history,
                           is_own_profile=True)


@app.route("/profile/<string:login>")
@login_required
def view_user_profile(login):
    connection = get_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT id, login, coins, prefix, created_at, last_login FROM users WHERE login = %s",
                (login,)
            )
            user = cursor.fetchone()

            if not user:
                flash(f"Пользователь '{login}' не найден")
                return redirect(url_for("profile_page"))

            if is_user_blocked(user["id"]):
                flash("Этот пользователь заблокирован")
                return redirect(url_for("profile_page"))

            cursor.execute("""
                SELECT item_name, purchased_at 
                FROM purchases 
                WHERE user_id = %s 
                ORDER BY purchased_at DESC 
                LIMIT 10
            """, (user["id"],))
            purchase_history = cursor.fetchall()

            is_own_profile = (user["id"] == session["user_id"])

    finally:
        connection.close()

    return render_template("profile.html",
                           user=user,
                           purchase_history=purchase_history,
                           is_own_profile=is_own_profile)


@app.route("/shop")
@login_required
def shop_page():
    connection = get_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT coins, prefix FROM users WHERE id = %s", (session["user_id"],))
            user = cursor.fetchone()

            cursor.execute("""
                SELECT item_name, price, purchased_at 
                FROM purchases 
                WHERE user_id = %s 
                ORDER BY purchased_at DESC 
                LIMIT 10
            """, (session["user_id"],))
            purchase_history = cursor.fetchall()
    finally:
        connection.close()

    return render_template("shop.html",
                           items=SHOP_ITEMS,
                           user_coins=user['coins'],
                           user_prefix=user['prefix'],
                           purchase_history=purchase_history)


@app.route("/buy/<int:item_id>", methods=["POST"])
@login_required
def buy_item(item_id):
    item = next((item for item in SHOP_ITEMS if item["id"] == item_id), None)

    if not item:
        flash("Товар не найден!")
        return redirect(url_for("shop_page"))

    connection = get_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT coins, prefix FROM users WHERE id = %s", (session["user_id"],))
            user = cursor.fetchone()

            if user['coins'] < item['price']:
                flash(f"Недостаточно монет! Нужно {item['price']} монет, у вас {user['coins']}")
                return redirect(url_for("shop_page"))

            cursor.execute(
                "UPDATE users SET coins = coins - %s WHERE id = %s",
                (item['price'], session["user_id"])
            )

            if 'prefix' in item:
                cursor.execute(
                    "UPDATE users SET prefix = %s WHERE id = %s",
                    (item['prefix'], session["user_id"])
                )
                flash(f"Поздравляем! Вы купили префикс {item['prefix']}!")

            elif 'coins' in item:
                cursor.execute(
                    "UPDATE users SET coins = coins + %s WHERE id = %s",
                    (item['coins'], session["user_id"])
                )
                flash(f"Вы успешно купили {item['coins']} монет!")

            cursor.execute(
                "INSERT INTO purchases (user_id, item_name, price) VALUES (%s, %s, %s)",
                (session["user_id"], item['name'], item['price'])
            )

            connection.commit()

    except Exception as e:
        connection.rollback()
        flash(f"Ошибка при покупке: {str(e)}")
    finally:
        connection.close()

    return redirect(url_for("shop_page"))


@app.route("/rules")
def rules_page():
    init_rules_table()

    connection = get_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT * FROM rules ORDER BY order_num, id")
            rules = cursor.fetchall()
    finally:
        connection.close()

    return render_template("rules.html", rules=rules)


@app.route("/logout")
def logout():
    session.clear()
    flash("Вы вышли из системы")
    return redirect(url_for("login_page"))


@app.route("/support", methods=["GET", "POST"])
@login_required
def support_page():
    if request.method == "POST":
        message = request.form.get("message", "").strip()
        subject = request.form.get("subject", "").strip()

        if not message:
            flash("Пожалуйста, введите текст обращения")
            return redirect(url_for("support_page"))

        if not subject:
            subject = "Без темы"

        connection = get_connection()
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT id, login, coins, prefix FROM users WHERE id = %s",
                    (session["user_id"],)
                )
                user = cursor.fetchone()

                cursor.execute("""
                    CREATE TABLE IF NOT EXISTS support_requests (
                        id INT AUTO_INCREMENT PRIMARY KEY,
                        user_id INT NOT NULL,
                        subject VARCHAR(255),
                        message TEXT NOT NULL,
                        status VARCHAR(50) DEFAULT 'pending',
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                    )
                """)

                cursor.execute(
                    "INSERT INTO support_requests (user_id, subject, message, status) VALUES (%s, %s, %s, 'pending')",
                    (session["user_id"], subject, message)
                )
                support_id = cursor.lastrowid
                connection.commit()
        except Exception as e:
            print(f"Ошибка БД: {e}")
            flash("Произошла ошибка при сохранении обращения")
            return redirect(url_for("support_page"))
        finally:
            connection.close()

        prefix_text = f"{user['prefix']} " if user['prefix'] else ""
        base_url = request.host_url.rstrip('/')
        accept_url = f"{base_url}/support/accept/{support_id}/{user['id']}"
        reject_url = f"{base_url}/support/reject/{support_id}/{user['id']}"

        embed = {
            "title": "📨 Новое обращение в поддержку",
            "color": 0x5865F2,
            "fields": [
                {
                    "name": "📋 Тема",
                    "value": subject,
                    "inline": False
                },
                {
                    "name": "👤 Пользователь",
                    "value": f"{prefix_text}{user['login']} (ID: {user['id']})",
                    "inline": True
                },
                {
                    "name": "💰 Монет",
                    "value": str(user['coins']),
                    "inline": True
                },
                {
                    "name": "📝 Сообщение",
                    "value": message[:1000],
                    "inline": False
                },
                {
                    "name": "🔗 Действия",
                    "value": f"✅ [Принять заявку]({accept_url})\n❌ [Отклонить заявку]({reject_url})",
                    "inline": False
                }
            ],
            "footer": {
                "text": f"ID обращения: {support_id}"
            }
        }

        try:
            data = {
                "content": f"🔔 **Новое обращение** от {prefix_text}{user['login']}",
                "embeds": [embed]
            }

            response = requests.post(DISCORD_WEBHOOK_URL, json=data)
            response.raise_for_status()
            flash("✅ Ваше обращение успешно отправлено!")

        except requests.exceptions.RequestException as e:
            print(f"Ошибка отправки в Discord: {e}")
            flash("❌ Произошла ошибка при отправке обращения.")

        return redirect(url_for("support_page"))

    return render_template("support.html")


@app.route("/api/notifications")
@login_required
def get_notifications():
    connection = get_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT id, title, message, type, is_read, created_at 
                FROM notifications 
                WHERE user_id = %s 
                ORDER BY created_at DESC 
                LIMIT 50
            """, (session["user_id"],))
            notifications = cursor.fetchall()

            cursor.execute("""
                SELECT COUNT(*) as count 
                FROM notifications 
                WHERE user_id = %s AND is_read = FALSE
            """, (session["user_id"],))
            unread_count = cursor.fetchone()['count']

            for notif in notifications:
                notif['formatted_time'] = notif['created_at'].strftime('%d.%m.%Y %H:%M')
                notif['is_read'] = bool(notif['is_read'])

            return jsonify({
                'success': True,
                'notifications': notifications,
                'unread_count': unread_count
            })
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})
    finally:
        connection.close()


@app.route("/api/notifications/unread-count")
@login_required
def get_unread_count():
    connection = get_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT COUNT(*) as count 
                FROM notifications 
                WHERE user_id = %s AND is_read = FALSE
            """, (session["user_id"],))
            result = cursor.fetchone()
            return jsonify({'success': True, 'count': result['count']})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})
    finally:
        connection.close()


@app.route("/api/notifications/mark-read", methods=["POST"])
@login_required
def mark_notification_read():
    data = request.get_json()
    notification_id = data.get('notification_id')
    action = data.get('action')

    connection = get_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT n.*, u.login as user_login 
                FROM notifications n
                JOIN users u ON n.user_id = u.id
                WHERE n.id = %s AND n.user_id = %s
            """, (notification_id, session["user_id"]))
            notification = cursor.fetchone()

            if not notification:
                return jsonify({'success': False, 'error': 'Уведомление не найдено'})

            cursor.execute(
                "UPDATE notifications SET is_read = TRUE WHERE id = %s",
                (notification_id,)
            )

            if notification['type'] == 'support_response':
                status_text = "принята ✅" if action == 'accept' else "отклонена ❌"

                embed = {
                    "title": "📝 Ответ на обращение",
                    "color": 0x00FF00 if action == 'accept' else 0xFF0000,
                    "fields": [
                        {
                            "name": "👤 Пользователь",
                            "value": notification['user_login'],
                            "inline": True
                        },
                        {
                            "name": "📋 Статус",
                            "value": status_text,
                            "inline": True
                        },
                        {
                            "name": "📝 Ответ администратора",
                            "value": notification['message'],
                            "inline": False
                        }
                    ]
                }

                data = {
                    "content": f"🔔 Пользователь {notification['user_login']} {status_text} ответ на обращение",
                    "embeds": [embed]
                }

                try:
                    requests.post(DISCORD_WEBHOOK_URL, json=data)
                except Exception as e:
                    print(f"Ошибка отправки в Discord: {e}")

            connection.commit()
            return jsonify({'success': True})

    except Exception as e:
        connection.rollback()
        return jsonify({'success': False, 'error': str(e)})
    finally:
        connection.close()


@app.route("/api/notifications/mark-all-read", methods=["POST"])
@login_required
def mark_all_read():
    connection = get_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                "UPDATE notifications SET is_read = TRUE WHERE user_id = %s",
                (session["user_id"],)
            )
            connection.commit()
            return jsonify({'success': True})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})
    finally:
        connection.close()


def send_notification(user_id, title, message, notification_type='info', support_request_id=None):
    connection = get_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute("""
                INSERT INTO notifications (user_id, support_request_id, title, message, type)
                VALUES (%s, %s, %s, %s, %s)
            """, (user_id, support_request_id, title, message, notification_type))
            connection.commit()
            print(f"Уведомление отправлено пользователю {user_id}: {title}")
            return True
    except Exception as e:
        print(f"Ошибка отправки уведомления: {e}")
        return False
    finally:
        connection.close()

@app.route("/discord/interaction", methods=["POST"])
def discord_interaction():
    data = request.get_json()
    if data.get('type') == 1:
        return jsonify({'type': 1})
    if data.get('type') == 2:
        custom_id = data.get('data', {}).get('custom_id', '')
        parts = custom_id.split('_')
        if len(parts) >= 3:
            action = parts[0]
            support_id = int(parts[1])
            user_id = int(parts[2])
            connection = get_connection()
            try:
                with connection.cursor() as cursor:
                    cursor.execute("""
                        SELECT sr.*, u.login as user_login 
                        FROM support_requests sr
                        JOIN users u ON sr.user_id = u.id
                        WHERE sr.id = %s
                    """, (support_id,))
                    support_request = cursor.fetchone()

                    if not support_request:
                        return jsonify({
                            'type': 4,
                            'data': {
                                'content': '❌ Обращение не найдено!'
                            }
                        })

                    new_status = 'accepted' if action == 'accept' else 'rejected'
                    cursor.execute(
                        "UPDATE support_requests SET status = %s WHERE id = %s",
                        (new_status, support_id)
                    )
                    connection.commit()
                    if action == 'accept':
                        title = "✅ Обращение принято"
                        message = f"Ваше обращение по теме '{support_request['subject']}' принято в обработку. Администратор скоро свяжется с вами."
                        notification_type = 'success'
                    else:
                        title = "❌ Обращение отклонено"
                        message = f"Ваше обращение по теме '{support_request['subject']}' было отклонено."
                        notification_type = 'error'

                    send_notification(
                        user_id=user_id,
                        title=title,
                        message=message,
                        notification_type=notification_type,
                        support_request_id=support_id
                    )

                    response_text = f"✅ Заявка #{support_id} от {support_request['user_login']} была **принята**!" if action == 'accept' else f"❌ Заявка #{support_id} от {support_request['user_login']} была **отклонена**!"

                    return jsonify({
                        'type': 4,
                        'data': {
                            'content': response_text,
                            'flags': 64
                        }
                    })

            except Exception as e:
                print(f"Ошибка обработки кнопки: {e}")
                return jsonify({
                    'type': 4,
                    'data': {
                        'content': '❌ Произошла ошибка при обработке запроса',
                        'flags': 64
                    }
                })
            finally:
                connection.close()

    return jsonify({'type': 1})


@app.route("/support/accept/<int:support_id>/<int:user_id>")
def accept_support(support_id, user_id):
    connection = get_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT sr.*, u.login as user_login 
                FROM support_requests sr
                JOIN users u ON sr.user_id = u.id
                WHERE sr.id = %s
            """, (support_id,))
            support_request = cursor.fetchone()

            if not support_request:
                return "Обращение не найдено", 404

            cursor.execute(
                "UPDATE support_requests SET status = 'accepted' WHERE id = %s",
                (support_id,)
            )
            connection.commit()

            send_notification(
                user_id=user_id,
                title="✅ Обращение принято",
                message=f"Ваше обращение по теме '{support_request['subject']}' принято в обработку.",
                notification_type='support_response',
                support_request_id=support_id
            )

            return """
            <html>
            <head><title>Заявка принята</title></head>
            <body style="font-family: Arial; text-align: center; padding: 50px;">
                <h1 style="color: green;">✅ Заявка принята!</h1>
                <p>Уведомление отправлено пользователю.</p>
                <a href="/">Вернуться на главную</a>
            </body>
            </html>
            """
    except Exception as e:
        return f"Ошибка: {e}", 500
    finally:
        connection.close()


@app.route("/support/reject/<int:support_id>/<int:user_id>")
def reject_support(support_id, user_id):
    connection = get_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT sr.*, u.login as user_login 
                FROM support_requests sr
                JOIN users u ON sr.user_id = u.id
                WHERE sr.id = %s
            """, (support_id,))
            support_request = cursor.fetchone()

            if not support_request:
                return "Обращение не найдено", 404

            cursor.execute(
                "UPDATE support_requests SET status = 'rejected' WHERE id = %s",
                (support_id,)
            )
            connection.commit()

            send_notification(
                user_id=user_id,
                title="❌ Обращение отклонено",
                message=f"Ваше обращение по теме '{support_request['subject']}' было отклонено.",
                notification_type='support_response',
                support_request_id=support_id
            )

            return """
            <html>
            <head><title>Заявка отклонена</title></head>
            <body style="font-family: Arial; text-align: center; padding: 50px;">
                <h1 style="color: red;">❌ Заявка отклонена</h1>
                <p>Уведомление отправлено пользователю.</p>
                <a href="/">Вернуться на главную</a>
            </body>
            </html>
            """
    except Exception as e:
        return f"Ошибка: {e}", 500
    finally:
        connection.close()

if __name__ == "__main__":
    init_users_table()
    init_rules_table()
    init_purchases_table()
    init_notifications_table()
    app.run(host="0.0.0.0", port=5000, debug=True)