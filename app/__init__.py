"""Apple BI Dashboard - Flask application factory."""
from __future__ import annotations

import os
import sqlite3
from pathlib import Path

from flask import Flask, g, jsonify, render_template

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB = ROOT / "data" / "apple_bi.db"


def get_db() -> sqlite3.Connection:
    """One read-only connection per request (the dashboard never writes)."""
    if "db" not in g:
        from flask import current_app
        uri = f"file:{current_app.config['DATABASE']}?mode=ro"
        g.db = sqlite3.connect(uri, uri=True, check_same_thread=False)
    return g.db


def create_app(db_path: str | os.PathLike | None = None) -> Flask:
    app = Flask(__name__)
    app.config["DATABASE"] = str(db_path or os.environ.get("APPLE_BI_DB", DEFAULT_DB))
    app.json.sort_keys = False  # keep API field order as written

    if not Path(app.config["DATABASE"]).exists():
        raise RuntimeError(f"Database not found at {app.config['DATABASE']}. "
                           "Run: python etl/build_db.py")

    from .dimensions import Dimensions
    with sqlite3.connect(f"file:{app.config['DATABASE']}?mode=ro", uri=True) as con:
        app.extensions["dims"] = Dimensions.load(con)

    from .api import api
    app.register_blueprint(api, url_prefix="/api")

    @app.teardown_appcontext
    def close_db(_exc):
        db = g.pop("db", None)
        if db is not None:
            db.close()

    @app.get("/")
    def index():
        return render_template("index.html")

    @app.errorhandler(404)
    def not_found(_e):
        return jsonify(error={"code": "not_found", "message": "Resource not found"}), 404

    @app.errorhandler(500)
    def server_error(_e):
        return jsonify(error={"code": "server_error", "message": "Unexpected server error"}), 500

    return app
