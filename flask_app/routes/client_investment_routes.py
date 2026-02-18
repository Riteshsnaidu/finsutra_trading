"""
Client Investment Routes
"""

from flask import Blueprint, render_template, jsonify

investment_bp = Blueprint('investment', __name__)

@investment_bp.route('/client/investment')
def investment_dashboard():
    """Client investment dashboard"""
    return render_template('client/investment.html')

@investment_bp.route('/api/investment/portfolio')
def get_portfolio():
    """Get client investment portfolio"""
    return jsonify({
        'virtual_balance': 1000000,
        'real_balance': 500000,
        'total_investment': 1500000,
        'current_value': 1525000,
        'profit_loss': 25000
    })
