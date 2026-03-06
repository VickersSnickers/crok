"""
Vulnerable Web Application for Security Testing
WARNING: This application contains intentional security vulnerabilities.
DO NOT deploy to production or expose to public networks.
"""

from flask import Flask, request, render_template_string, redirect, url_for, session, make_response
import sqlite3
import hashlib
import os

app = Flask(__name__)
app.secret_key = 'hardcoded_secret_key_123'  # Vulnerability: Hardcoded secret

DATABASE = 'vulnerable_db.sqlite'

# HTML Templates with vulnerabilities
HOME_TEMPLATE = """
<!DOCTYPE html>
<html>
<head><title>Vulnerable App</title></head>
<body>
    <h1>Welcome to the Vulnerable Web App</h1>
    <nav>
        <a href="/">Home</a> |
        <a href="/login">Login</a> |
        <a href="/register">Register</a> |
        <a href="/search">Search</a> |
        <a href="/profile">Profile</a> |
        <a href="/users">Users</a> |
        <a href="/admin">Admin</a> |
        <a href="/api/data">API</a>
    </nav>
    <hr>
    <p>This application contains intentional security vulnerabilities for testing purposes.</p>
</body>
</html>
"""

LOGIN_TEMPLATE = """
<!DOCTYPE html>
<html>
<head><title>Login</title></head>
<body>
    <h1>Login</h1>
    <form method="POST" action="/login">
        <label>Username: <input type="text" name="username"></label><br><br>
        <label>Password: <input type="password" name="password"></label><br><br>
        <button type="submit">Login</button>
    </form>
    <p>{{ message }}</p>
</body>
</html>
"""

SEARCH_TEMPLATE = """
<!DOCTYPE html>
<html>
<head><title>Search</title></head>
<body>
    <h1>Product Search</h1>
    <form method="GET" action="/search">
        <input type="text" name="q" value="{{ query }}" placeholder="Search products...">
        <button type="submit">Search</button>
    </form>
    <h2>Results:</h2>
    <div>{{ results|safe }}</div>
</body>
</html>
"""

PROFILE_TEMPLATE = """
<!DOCTYPE html>
<html>
<head><title>Profile</title></head>
<body>
    <h1>User Profile</h1>
    <form method="POST" action="/profile">
        <label>Username: <input type="text" name="username" value="{{ username }}"></label><br><br>
        <label>Email: <input type="text" name="email" value="{{ email }}"></label><br><br>
        <label>Bio: <textarea name="bio">{{ bio }}</textarea></label><br><br>
        <button type="submit">Update Profile</button>
    </form>
    <h2>Your Info:</h2>
    <p>Welcome, {{ username }}!</p>
    <p>Email: {{ email }}</p>
    <p>Bio: {{ bio|safe }}</p>
</body>
</html>
"""

REGISTER_TEMPLATE = """
<!DOCTYPE html>
<html>
<head><title>Register</title></head>
<body>
    <h1>Register</h1>
    <form method="POST" action="/register">
        <label>Username: <input type="text" name="username"></label><br><br>
        <label>Email: <input type="text" name="email"></label><br><br>
        <label>Password: <input type="password" name="password"></label><br><br>
        <button type="submit">Register</button>
    </form>
    <p>{{ message }}</p>
</body>
</html>
"""

ADMIN_TEMPLATE = """
<!DOCTYPE html>
<html>
<head><title>Admin Panel</title></head>
<body>
    <h1>Admin Panel</h1>
    <p>Secret admin area. Only authorized users should see this.</p>
    <h2>All Users:</h2>
    <table border="1">
        <tr><th>ID</th><th>Username</th><th>Email</th><th>Password Hash</th></tr>
        {% for user in users %}
        <tr><td>{{ user[0] }}</td><td>{{ user[1] }}</td><td>{{ user[2] }}</td><td>{{ user[3] }}</td></tr>
        {% endfor %}
    </table>
    <h2>Debug Info:</h2>
    <pre>{{ debug_info }}</pre>
</body>
</html>
"""

USERS_TEMPLATE = """
<!DOCTYPE html>
<html>
<head><title>Users</title></head>
<body>
    <h1>User Directory</h1>
    <p>View user profiles by ID:</p>
    <form method="GET" action="/users">
        <input type="number" name="id" placeholder="User ID" value="{{ user_id }}">
        <button type="submit">View</button>
    </form>
    {% if user %}
    <h2>User Info:</h2>
    <p>Username: {{ user[1] }}</p>
    <p>Email: {{ user[2] }}</p>
    <p>Bio: {{ user[3]|safe }}</p>
    {% endif %}
</body>
</html>
"""

API_TEMPLATE = """
<!DOCTYPE html>
<html>
<head><title>API</title></head>
<body>
    <h1>API Endpoint</h1>
    <p>Current user: {{ current_user }}</p>
    <p>Session data: {{ session_data }}</p>
    <h2>Server Info:</h2>
    <pre>{{ server_info }}</pre>
</body>
</html>
"""


def get_db():
    """Get database connection"""
    conn = sqlite3.connect(DATABASE)
    return conn


def init_db():
    """Initialize the database with sample data"""
    conn = get_db()
    cursor = conn.cursor()
    
    # Create users table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE,
            email TEXT,
            password TEXT,
            bio TEXT
        )
    ''')
    
    # Create products table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT,
            description TEXT,
            price REAL
        )
    ''')
    
    # Insert sample data
    try:
        cursor.execute("INSERT INTO users (username, email, password, bio) VALUES (?, ?, ?, ?)",
                      ('admin', 'admin@example.com', hashlib.md5(b'admin123').hexdigest(), 'System administrator'))
        cursor.execute("INSERT INTO users (username, email, password, bio) VALUES (?, ?, ?, ?)",
                      ('user1', 'user1@example.com', hashlib.md5(b'password1').hexdigest(), 'Regular user'))
        cursor.execute("INSERT INTO users (username, email, password, bio) VALUES (?, ?, ?, ?)",
                      ('user2', 'user2@example.com', hashlib.md5(b'password2').hexdigest(), '<script>alert(\"XSS\")</script>'))
        
        cursor.execute("INSERT INTO products (name, description, price) VALUES (?, ?, ?)",
                      ('Widget', 'A useful widget', 9.99))
        cursor.execute("INSERT INTO products (name, description, price) VALUES (?, ?, ?)",
                      ('Gadget', 'An amazing gadget', 19.99))
        cursor.execute("INSERT INTO products (name, description, price) VALUES (?, ?, ?)",
                      ('Gizmo', 'A cool gizmo', 14.99))
        
        conn.commit()
    except sqlite3.IntegrityError:
        pass  # Data already exists
    
    conn.close()


@app.route('/')
def home():
    return render_template_string(HOME_TEMPLATE)


@app.route('/login', methods=['GET', 'POST'])
def login():
    message = ''
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        
        # Vulnerability: SQL Injection
        conn = get_db()
        cursor = conn.cursor()
        query = f"SELECT * FROM users WHERE username = '{username}' AND password = '{hashlib.md5(password.encode()).hexdigest()}'"
        try:
            cursor.execute(query)
            user = cursor.fetchone()
            if user:
                session['user_id'] = user[0]
                session['username'] = user[1]
                session['is_admin'] = user[1] == 'admin'
                return redirect(url_for('admin') if user[1] == 'admin' else url_for('profile'))
            else:
                message = 'Invalid credentials'
        except Exception as e:
            message = f'Error: {str(e)}'
        finally:
            conn.close()
    
    return render_template_string(LOGIN_TEMPLATE, message=message)


@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('home'))


@app.route('/register', methods=['GET', 'POST'])
def register():
    message = ''
    if request.method == 'POST':
        username = request.form['username']
        email = request.form['email']
        password = request.form['password']
        
        # Vulnerability: SQL Injection + Weak password hashing
        conn = get_db()
        cursor = conn.cursor()
        try:
            password_hash = hashlib.md5(password.encode()).hexdigest()
            query = f"INSERT INTO users (username, email, password) VALUES ('{username}', '{email}', '{password_hash}')"
            cursor.execute(query)
            conn.commit()
            message = 'Registration successful! Please login.'
        except sqlite3.IntegrityError:
            message = 'Username already exists'
        except Exception as e:
            message = f'Error: {str(e)}'
        finally:
            conn.close()
    
    return render_template_string(REGISTER_TEMPLATE, message=message)


@app.route('/search', methods=['GET'])
def search():
    query = request.args.get('q', '')
    results = ''
    
    if query:
        conn = get_db()
        cursor = conn.cursor()
        # Vulnerability: SQL Injection + XSS in results
        sql_query = f"SELECT name, description, price FROM products WHERE name LIKE '%{query}%' OR description LIKE '%{query}%'"
        try:
            cursor.execute(sql_query)
            products = cursor.fetchall()
            if products:
                results = '<ul>'
                for product in products:
                    results += f'<li><strong>{product[0]}</strong>: {product[1]} - ${product[2]}</li>'
                results += '</ul>'
            else:
                results = f'<p>No products found matching "{query}"</p>'
        except Exception as e:
            results = f'<p>Error: {str(e)}</p>'
        finally:
            conn.close()
    
    return render_template_string(SEARCH_TEMPLATE, query=query, results=results)


@app.route('/profile', methods=['GET', 'POST'])
def profile():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    user_id = session['user_id']
    username = session.get('username', '')
    email = ''
    bio = ''
    
    if request.method == 'POST':
        username = request.form['username']
        email = request.form['email']
        bio = request.form['bio']
        
        conn = get_db()
        cursor = conn.cursor()
        # Vulnerability: SQL Injection + No CSRF protection
        query = f"UPDATE users SET username = '{username}', email = '{email}', bio = '{bio}' WHERE id = {user_id}"
        try:
            cursor.execute(query)
            conn.commit()
            session['username'] = username
        except Exception as e:
            pass
        finally:
            conn.close()
    else:
        conn = get_db()
        cursor = conn.cursor()
        query = f"SELECT username, email, bio FROM users WHERE id = {user_id}"
        try:
            cursor.execute(query)
            user = cursor.fetchone()
            if user:
                username, email, bio = user
        except Exception as e:
            pass
        finally:
            conn.close()
    
    return render_template_string(PROFILE_TEMPLATE, 
                                  username=username, 
                                  email=email, 
                                  bio=bio)


@app.route('/users')
def users():
    user_id = request.args.get('id', '1')
    user = None
    
    conn = get_db()
    cursor = conn.cursor()
    # Vulnerability: SQL Injection + IDOR (Insecure Direct Object Reference)
    query = f"SELECT * FROM users WHERE id = {user_id}"
    try:
        cursor.execute(query)
        user = cursor.fetchone()
    except Exception as e:
        pass
    finally:
        conn.close()
    
    return render_template_string(USERS_TEMPLATE, user=user, user_id=user_id)


@app.route('/admin')
def admin():
    # Vulnerability: Broken Access Control (only checks session, easy to bypass)
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT id, username, email, password FROM users")
    users = cursor.fetchall()
    conn.close()
    
    # Vulnerability: Information Disclosure
    debug_info = {
        'secret_key': app.secret_key,
        'session': dict(session),
        'headers': dict(request.headers),
        'environment': dict(os.environ)
    }
    
    return render_template_string(ADMIN_TEMPLATE, users=users, debug_info=debug_info)


@app.route('/api/data')
def api_data():
    # Vulnerability: Sensitive data exposure via API
    response_data = {
        'current_user': session.get('username', 'anonymous'),
        'session_data': dict(session),
        'server_info': {
            'path': request.path,
            'args': dict(request.args),
            'cookies': dict(request.cookies),
            'user_agent': request.user_agent.string,
            'remote_addr': request.remote_addr
        }
    }
    
    # Vulnerability: Debug mode information
    if request.args.get('debug'):
        response_data['app_config'] = app.config
        response_data['modules'] = list(__import__('sys').modules.keys())
    
    return render_template_string(API_TEMPLATE, 
                                  current_user=response_data['current_user'],
                                  session_data=response_data['session_data'],
                                  server_info=response_data['server_info'])


@app.route('/debug')
def debug():
    # Vulnerability: Debug endpoint exposing sensitive information
    import sys
    debug_info = {
        'python_version': sys.version,
        'flask_version': __import__('flask').__version__,
        'environment_variables': dict(os.environ),
        'installed_packages': list(__import__('sys').modules.keys()),
        'database': DATABASE,
        'secret_key': app.secret_key
    }
    return str(debug_info)


@app.route('/file')
def file_viewer():
    # Vulnerability: Local File Inclusion (LFI)
    filename = request.args.get('name', 'README.md')
    try:
        with open(filename, 'r') as f:
            content = f.read()
        return f'<pre>{content}</pre>'
    except Exception as e:
        return f'Error: {str(e)}'


@app.route('/redirect')
def redirect_url():
    # Vulnerability: Open Redirect
    url = request.args.get('url', '/')
    return redirect(url)


@app.route('/comment', methods=['POST'])
def comment():
    # Vulnerability: Stored XSS
    comment = request.form.get('comment', '')
    # In a real app, this would be stored in a database
    # For demo, we just reflect it back
    return f'<p>Your comment: {comment}</p>'


if __name__ == '__main__':
    init_db()
    # Vulnerability: Running with debug=True in production
    app.run(host='0.0.0.0', port=8080, debug=True)
