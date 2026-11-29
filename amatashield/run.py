"""Start the AmataShield development server:  python run.py
On a host, point the web server at the WSGI object:  gunicorn run:app   (or  wsgi:application)"""
import os

from backend.app import create_app

app = create_app()
application = app   # some hosts (e.g. PythonAnywhere) look for the name "application"

if __name__ == "__main__":
    app.run(host=os.getenv("HOST", "127.0.0.1"), port=int(os.getenv("PORT", "8000")), debug=os.getenv("FLASK_DEBUG") == "1")
