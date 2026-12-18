import os
import secrets
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, jsonify, render_template
from flask_wtf.csrf import CSRFProtect

from database import initialize_database
from routes.academics import register_academics_routes
from routes.auth import register_auth_routes
from routes.workspace import register_workspace_routes

load_dotenv()


def _resolve_secret_key(root_path: str) -> str:
    env_key = os.environ.get("CAMPUSFLOW_SECRET_KEY") or os.environ.get("SECRET_KEY")
    if env_key:
        return env_key
    secret_file = Path(root_path) / "instance" / ".secret_key"
    secret_file.parent.mkdir(parents=True, exist_ok=True)
    if secret_file.is_file():
        saved = secret_file.read_text(encoding="utf-8").strip()
        if saved:
            return saved
    generated = secrets.token_hex(32)
    secret_file.write_text(generated, encoding="utf-8")
    return generated


def create_app() -> Flask:
    application = Flask(__name__)

    profile_upload_folder = Path(application.root_path) / "static" / "uploads"
    profile_upload_folder.mkdir(parents=True, exist_ok=True)

    doc_upload_folder = Path(application.root_path) / "instance" / "uploads" / "documents"
    doc_upload_folder.mkdir(parents=True, exist_ok=True)

    application.config["UPLOAD_FOLDER"] = str(profile_upload_folder)
    application.config["DOCUMENT_UPLOAD_FOLDER"] = str(doc_upload_folder)
    application.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024  # 10 MB max
    application.config["SECRET_KEY"] = _resolve_secret_key(application.root_path)
    application.config["SESSION_COOKIE_HTTPONLY"] = True
    application.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    if os.environ.get("CAMPUSFLOW_SECURE_COOKIES", "").lower() in {"1", "true", "yes"}:
        application.config["SESSION_COOKIE_SECURE"] = True

    CSRFProtect(application)
    initialize_database()

    register_auth_routes(application)
    register_academics_routes(application)
    register_workspace_routes(application)

    @application.route("/health")
    def health():
        return jsonify({"status": "ok", "app": "CampusFlow"}), 200

    @application.errorhandler(404)
    def not_found(_err):
        return render_template("error.html", code=404, title="Page Not Found", message="The workspace page you requested could not be found."), 404

    @application.errorhandler(413)
    def file_too_large(_err):
        return render_template("error.html", code=413, title="File Too Large", message="Uploaded files must be 10 MB or smaller."), 413

    @application.errorhandler(500)
    def server_error(_err):
        return render_template("error.html", code=500, title="Server Error", message="Something went wrong on our side. Please try again."), 500

    return application


app = create_app()

if __name__ == "__main__":
    debug_mode = os.environ.get("FLASK_DEBUG", "0").lower() in {"1", "true", "yes"}
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=debug_mode)
