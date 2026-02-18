from functools import wraps
from flask import session, jsonify

def client_login_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if not session.get("client_code"):
            return jsonify({
                "status": "error",
                "message": "Client not authenticated"
            }), 401
        return f(*args, **kwargs)
    return wrapper
