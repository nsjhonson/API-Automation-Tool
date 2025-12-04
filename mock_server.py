from flask import Flask, jsonify, request

app = Flask(__name__)

@app.route("/hello", methods=["GET"])
def hello():
    return jsonify({"message": "Hello from mock server"}), 200

@app.route("/echo", methods=["POST"])
def echo():
    data = request.get_json() or {}
    return jsonify({"received": data}), 201

if __name__ == "__main__":
    print("🚀 Starting mock server...")
    app.run(host="127.0.0.1", port=5000, debug=True)
