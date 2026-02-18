# file: finsutra_trading/dummy_positions_api.py
from flask import Flask, jsonify

app = Flask(__name__)

@app.route("/client/api/<client_code>/positions", methods=["GET"])
def get_positions(client_code):
    # Dummy/fake positions data
    positions = [
        {
            "symbol": "AAPL",
            "quantity": 10,
            "avg_price": 150.25,
            "current_price": 155.30,
            "profit_loss": 51.5
        },
        {
            "symbol": "TSLA",
            "quantity": 5,
            "avg_price": 720.00,
            "current_price": 735.10,
            "profit_loss": 75.5
        }
    ]
    return jsonify({
        "client_code": client_code,
        "positions": positions
    })

if __name__ == "__main__":
    app.run(debug=True, port=5000)
