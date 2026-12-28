#!/usr/bin/env python3
"""PearPort — GPS location spoofing tool for iOS devices."""

import os
import sys
import time
import signal
import argparse
import warnings
import webbrowser


def handle_ctrl_c():
    """Shut down cleanly on the first Ctrl+C, and force quit on a second one.

    One-file builds receive each Ctrl+C twice, from the terminal and from their
    bootloader, so a signal right after the first is the same key press.
    """
    first = None

    def on_interrupt(signum, frame):
        nonlocal first
        now = time.monotonic()
        if first is None:
            first = now
            raise KeyboardInterrupt
        if now - first > 1:
            os._exit(130)

    signal.signal(signal.SIGINT, on_interrupt)


def main():
    from src import __version__

    parser = argparse.ArgumentParser(description="PearPort — GPS spoofing for iOS")
    parser.add_argument('--version', action='version', version=f'PearPort {__version__}')
    parser.add_argument('--no-browser', action='store_true', help='Skip auto opening the browser')
    parser.add_argument('--port', type=int, help='Specify port number')
    parser.add_argument('--wifihost', type=str, help='Specify the wifi IP address to connect to')
    parser.add_argument('--udid', type=str, help='Specify the device udid to target')
    parser.add_argument('--debug', action='store_true', help='Enable debug logging and print system diagnostics')
    args = parser.parse_args()

    print(f'PearPort v{__version__}')

    # Windows admin check
    if sys.platform == 'win32':
        import pyuac
        if os.environ.get('_PYI_SPLASH_IPC'):
            try:
                import pyi_splash
                pyi_splash.update_text('UI Loaded ...')
                pyi_splash.close()
            except Exception:
                pass
        if not pyuac.isUserAdmin():
            print("Relaunching as Admin")
            pyuac.runAsAdmin()
            return

    if args.debug:
        from src.utils import print_diagnostics_banner
        print_diagnostics_banner()

    # From a text menu library that pymobiledevice3 loads and PearPort doesn't use
    warnings.filterwarnings('ignore', message='unknown terminal capability')

    from src.app import create_app
    from src.utils import try_bind_listener_on_free_port

    app = create_app(wifihost=args.wifihost, target_udid=args.udid, debug=args.debug)
    chosen_port = try_bind_listener_on_free_port(7654, override_port=args.port)

    if not args.no_browser:
        def open_browser():
            time.sleep(2)
            webbrowser.get().open(f'http://localhost:{chosen_port}')
        import threading
        threading.Thread(target=open_browser, daemon=True).start()

    handle_ctrl_c()
    try:
        app.run(debug=False, use_reloader=False, port=chosen_port, host='0.0.0.0')
    except KeyboardInterrupt:
        pass
    finally:
        # These threads are not daemons, so the process can't exit until they stop
        from src.device import state
        from src.location import stop_session
        try:
            stop_session()
        finally:
            state.terminate_tunnel = True


if __name__ == '__main__':
    main()
