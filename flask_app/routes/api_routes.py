from flask import Blueprint, jsonify, request
from datetime import datetime

api_bp = Blueprint('api', __name__, url_prefix='/api')

@api_bp.route('/client/<client_code>/auto-bot-status', methods=['GET'])
def auto_bot_status(client_code):
    return jsonify({
        "status": "success",
        "client_code": client_code,
        "bot_status": "ACTIVE",
        "message": "Auto trading bot is running",
        "timestamp": datetime.now().isoformat()
    })

@api_bp.route('/client/<client_code>/auto-start-bot', methods=['POST'])
def auto_start_bot(client_code):
    data = request.get_json() or {}
    return jsonify({
        "status": "success",
        "client_code": client_code,
        "action": "bot_started",
        "message": f"Auto bot started for {client_code}",
        "data": data,
        "timestamp": datetime.now().isoformat()
    }), 200

@api_bp.route('/test', methods=['GET'])
def api_test():
    return jsonify({
        "status": "ok",
        "message": "API is working",
        "timestamp": datetime.now().isoformat()
    })
