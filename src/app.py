import os
import sys
import logging

from flask import Flask, jsonify, render_template, request

from src import __version__
from src.utils import can_create_tunnel, elevated_command, platform, shutdown_server
from src.device import TUNNEL_PRIVILEGE_ERROR, device_bp, state
from src.location import location_bp, stop_location


def _get_base_path():
    """Return base path for static/template files. Handles PyInstaller frozen exe."""
    if getattr(sys, 'frozen', False):
        return os.path.join(sys._MEIPASS, 'src')
    return os.path.dirname(os.path.abspath(__file__))


def _load_carto_key():
    """Return the CARTO API key the Standard map needs, or '' if there is none.

    carto_key.txt sits in the project root and is ignored by git. Builds bundle it.
    """
    try:
        path = os.path.join(os.path.dirname(_get_base_path()), 'carto_key.txt')
        with open(path, encoding='utf-8-sig') as f:  # Notepad may add a byte order mark
            return f.read().strip()
    except OSError:
        return ''


def create_app(wifihost=None, target_udid=None, debug=False):
    base = _get_base_path()
    app = Flask(
        __name__,
        static_folder=os.path.join(base, 'static'),
        template_folder=os.path.join(base, 'templates'),
    )

    # Configure logging
    handlers = [logging.StreamHandler()]
    if debug:
        handlers.append(logging.FileHandler('pearport_debug.log', mode='w'))

    logging.basicConfig(
        level=logging.DEBUG if debug else logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s" if debug else "%(asctime)s - %(levelname)s - %(message)s",
        handlers=handlers,
        force=True,
    )

    if debug:
        logging.getLogger("pymobiledevice3").setLevel(logging.DEBUG)
        logging.getLogger("werkzeug").setLevel(logging.DEBUG)
    else:
        logging.getLogger("pymobiledevice3").setLevel(logging.WARNING)
        logging.getLogger("werkzeug").setLevel(logging.WARNING)

    logging.getLogger("urllib3").setLevel(logging.WARNING)
    logging.getLogger("asyncio").setLevel(logging.WARNING)

    logger = logging.getLogger("PearPort")

    if debug:
        logger.debug("Debug logging enabled — writing to pearport_debug.log")

    sudo_message = ""
    if not can_create_tunnel():
        sudo_message = TUNNEL_PRIVILEGE_ERROR
        logger.warning(f"{TUNNEL_PRIVILEGE_ERROR} Run: {elevated_command()}")

    carto_key = _load_carto_key()
    if not carto_key:
        logger.warning("No carto_key.txt found, so the Standard map will say \"API key required\". See the README.")

    # Set device state from CLI args
    if wifihost:
        state.wifihost = wifihost
    if target_udid:
        state.udid = target_udid

    # Register blueprints
    app.register_blueprint(device_bp)
    app.register_blueprint(location_bp)

    @app.route('/')
    def index():
        return render_template('map.html', platform=platform, sudo_message=sudo_message, version=__version__,
                               carto_key=carto_key)

    @app.route('/exit', methods=['POST'])
    def exit_app():
        logger.warning("Exit PearPort")
        from src.device import state as dev_state

        def _stop_tunnel():
            dev_state.terminate_tunnel = True

        shutdown_server(stop_location, _stop_tunnel)
        return jsonify({"success": True, "message": "Server is shutting down..."})

    @app.errorhandler(Exception)
    def handle_exception(e):
        logger.error(f"Unhandled exception: {e}", exc_info=True)
        return jsonify({"error": str(e)}), 500

    return app
