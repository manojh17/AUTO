from flask import Flask
import threading
import subprocess
import time
import os

app = Flask(__name__)

# -------------------- FLASK ROUTE --------------------
@app.route('/')
def home():
    return "✅ Flask app is running and Telegram bot is active!"

# -------------------- BOT RUNNER ----------------------
def run_bot():
    """
    Run your bot.py file in a background process.
    The bot runs continuously while Flask handles web requests.
    """
    while True:
        print("🚀 Starting Telegram bot...")
        process = subprocess.Popen(["python", "igdownloader.py"])
        process.wait()  # Wait for bot.py to exit (crash or stop)
        print("⚠️ Bot stopped. Restarting in 5 seconds...")
        time.sleep(5)

# -------------------- MAIN ----------------------------
if __name__ == '__main__':
    # Start bot in background thread
    bot_thread = threading.Thread(target=run_bot, daemon=True)
    bot_thread.start()

    # Start Flask web app
    port = int(os.environ.get("PORT", 5800))
    app.run(host="0.0.0.0", port=port)
