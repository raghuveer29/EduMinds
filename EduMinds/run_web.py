"""
EduMinds AI – Web App Launcher
Run this from the EduMinds_Final directory:
    python run_web.py
Then open http://127.0.0.1:5000

Default logins:
    Ensure your database has a valid admin account if needed.
"""
import sys, os

# Ensure the project root is on the path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from web.app import app

if __name__ == "__main__":
    print("=" * 60)
    print("  EduMinds AI – Starting Web Server")
    print("  URL: http://127.0.0.1:5000")
    print("  Use your provisioned credentials to log in.")
    print("=" * 60)
    app.run(host="127.0.0.1", port=5000, debug=True)
