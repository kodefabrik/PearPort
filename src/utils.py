import os
import re
import sys
import shlex
import signal
import socket
import random
import asyncio
import threading
import logging
import platform as platform_mod
import subprocess
import shutil

import psutil

logger = logging.getLogger("PearPort")

# Platform detection
current_platform = sys.platform
platform = {
    'win32': 'Windows',
    'linux': 'Linux',
    'darwin': 'MacOS',
}.get(current_platform, 'Unknown')

is_windows = current_platform == 'win32'

# pymobiledevice3 needs the selector loop on Windows, where the default is the proactor loop
LOOP_FACTORY = asyncio.SelectorEventLoop if is_windows else None


def run_coroutine(coro):
    """asyncio.run() on the right event loop for this platform.

    Use this instead of asyncio.run(). It replaces the event loop policy, which
    Python 3.16 removes. asyncio.run() itself only accepts loop_factory from 3.12.
    """
    with asyncio.Runner(loop_factory=LOOP_FACTORY) as runner:
        return runner.run(coro)


CAP_NET_ADMIN = 12  # Linux capability bit required to create a TUN interface


def can_create_tunnel():
    """Whether this process may create the network interface iOS 17+ tunnels need."""
    if sys.platform == 'linux':
        # Check the capability rather than the uid: containers can run as root without it.
        try:
            with open('/proc/self/status') as f:
                for line in f:
                    if line.startswith('CapEff:'):
                        return bool(int(line.split()[1], 16) >> CAP_NET_ADMIN & 1)
        except (OSError, ValueError, IndexError):
            pass
        return os.geteuid() == 0
    if sys.platform == 'darwin':
        return os.geteuid() == 0
    return True  # Windows: already elevated, by the exe's manifest or by run.py


def elevated_command():
    """The shell command that restarts PearPort as root with the same arguments."""
    argv = sys.argv[1:] if getattr(sys, 'frozen', False) else sys.argv
    return shlex.join(['sudo', sys.executable, *argv])


def is_port_in_use(port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        return s.connect_ex(('localhost', port)) == 0


def try_bind_listener_on_free_port(preferred_port, override_port=None):
    min_port = 49215
    max_port = 65535

    chosen_port = override_port if override_port else preferred_port

    if is_port_in_use(chosen_port):
        chosen_port = random.randint(min_port, max_port)

    logger.info(f'Serving: http://localhost:{chosen_port}')
    return chosen_port


def terminate_threads():
    for thread in threading.enumerate():
        if thread != threading.main_thread():
            logger.info(f"thread: {thread}")
            terminate_flag = threading.Event()
            terminate_flag.set()


def clear_pearport():
    logger.info("clear any PearPort instances")
    substring = "PearPort"
    for process in psutil.process_iter(['pid', 'name']):
        if substring in process.info['name']:
            logger.info(f"Found process: {process.info['pid']} - {process.info['name']}")
            process.terminate()


def shutdown_server(stop_location_fn, stop_tunnel_fn):
    logger.warning("shutdown server")
    stop_location_fn()
    stop_tunnel_fn()
    terminate_threads()
    clear_pearport()
    logger.info("shutdown complete")
    os.kill(os.getpid(), signal.SIGINT)
    os._exit(0)


def remove_ansi_escape_codes(text):
    ansi_escape = re.compile(r'\x1b[^m]*m')
    return ansi_escape.sub('', text)


def print_diagnostics_banner():
    """Print a system diagnostics banner for troubleshooting."""
    lines = []

    # OS + version
    try:
        os_str = platform_mod.platform()
        if sys.platform == 'linux':
            try:
                release = platform_mod.freedesktop_os_release()
                os_str = f"{os_str} ({release.get('PRETTY_NAME', release.get('NAME', ''))})"
            except Exception:
                pass
        elif sys.platform == 'darwin':
            mac_ver = platform_mod.mac_ver()[0]
            if mac_ver:
                os_str = f"macOS {mac_ver}"
        elif sys.platform == 'win32':
            win_ver = platform_mod.win32_ver()
            if win_ver[0]:
                os_str = f"Windows {win_ver[0]} {win_ver[1]}"
    except Exception:
        os_str = "Could not determine"
    lines.append(("OS", os_str))

    # Python version
    try:
        frozen = getattr(sys, 'frozen', False)
        py_str = f"{sys.version.split()[0]} ({'frozen' if frozen else 'source'})"
    except Exception:
        py_str = "Could not determine"
    lines.append(("Python", py_str))

    # pymobiledevice3 version
    try:
        import importlib.metadata
        pmd3_ver = importlib.metadata.version('pymobiledevice3')
    except Exception:
        pmd3_ver = "Could not determine"
    lines.append(("pymobiledevice3", pmd3_ver))

    # Admin/root check
    try:
        if sys.platform == 'win32':
            import ctypes
            is_admin = bool(ctypes.windll.shell32.IsUserAnAdmin())
        else:
            is_admin = os.geteuid() == 0
        lines.append(("Admin/Root", "Yes" if is_admin else "No"))
    except Exception:
        lines.append(("Admin/Root", "Could not determine"))

    # usbmuxd (Linux, macOS)
    if sys.platform in ('linux', 'darwin'):
        try:
            found = any(
                p.info['name'] and 'usbmuxd' in p.info['name']
                for p in psutil.process_iter(['name'])
            )
            lines.append(("usbmuxd", "Running" if found else "Not running"))
        except Exception:
            lines.append(("usbmuxd", "Could not determine"))

    # TUN device (Linux)
    if sys.platform == 'linux':
        try:
            tun_exists = os.path.exists('/dev/net/tun')
            lines.append(("TUN device", "Available (/dev/net/tun)" if tun_exists else "Not available"))
        except Exception:
            lines.append(("TUN device", "Could not determine"))

    # iTunes/Apple Mobile Device Service (Windows)
    if sys.platform == 'win32':
        try:
            found = any(
                p.info['name'] and (
                    'AppleMobileDeviceService' in p.info['name']
                    or 'iTunes' in p.info['name']
                )
                for p in psutil.process_iter(['name'])
            )
            lines.append(("iTunes/AMDS", "Running" if found else "Not running"))
        except Exception:
            lines.append(("iTunes/AMDS", "Could not determine"))

    # Bonjour/Avahi
    try:
        if sys.platform == 'linux':
            svc_name = 'avahi-daemon'
        elif sys.platform == 'darwin':
            svc_name = 'mDNSResponder'
        elif sys.platform == 'win32':
            svc_name = 'mDNSResponder'
        else:
            svc_name = None

        if svc_name:
            found = any(
                p.info['name'] and svc_name in p.info['name']
                for p in psutil.process_iter(['name'])
            )
            lines.append(("Bonjour/Avahi", f"{svc_name} running" if found else f"{svc_name} not running"))
        else:
            lines.append(("Bonjour/Avahi", "Could not determine"))
    except Exception:
        lines.append(("Bonjour/Avahi", "Could not determine"))

    # Firewall (best-effort)
    try:
        fw_str = "Could not determine"
        if sys.platform == 'linux':
            if shutil.which('ufw'):
                result = subprocess.run(['ufw', 'status'], capture_output=True, text=True, timeout=5)
                if result.returncode == 0:
                    fw_str = result.stdout.strip().split('\n')[0]
            elif shutil.which('iptables'):
                result = subprocess.run(['iptables', '-L', '-n', '--line-numbers'], capture_output=True, text=True, timeout=5)
                if result.returncode == 0:
                    rule_count = sum(1 for line in result.stdout.strip().split('\n') if line and not line.startswith(('Chain', 'num')))
                    fw_str = f"iptables: {rule_count} rules"
        elif sys.platform == 'darwin':
            result = subprocess.run(['/usr/libexec/ApplicationFirewall/socketfilterfw', '--getglobalstate'],
                                    capture_output=True, text=True, timeout=5)
            if result.returncode == 0:
                fw_str = result.stdout.strip()
        elif sys.platform == 'win32':
            result = subprocess.run(['netsh', 'advfirewall', 'show', 'currentprofile'],
                                    capture_output=True, text=True, timeout=5)
            if result.returncode == 0:
                for line in result.stdout.split('\n'):
                    if 'State' in line:
                        fw_str = line.strip()
                        break
        lines.append(("Firewall", fw_str))
    except Exception:
        lines.append(("Firewall", "Could not determine"))

    # Network interfaces
    try:
        net_lines = []
        addrs = psutil.net_if_addrs()
        for iface, addr_list in sorted(addrs.items()):
            for addr in addr_list:
                if addr.family == socket.AF_INET and addr.address != '127.0.0.1':
                    net_lines.append(f"{iface}: {addr.address}")
        if not net_lines:
            net_lines = ["No non-loopback IPv4 interfaces found"]
    except Exception:
        net_lines = ["Could not determine"]

    # Print banner
    separator = "\u2500" * 42
    print(f"\n{separator}")
    print("  PearPort Debug Diagnostics")
    print(separator)

    # Calculate label width for alignment
    label_width = max(len(label) for label, _ in lines)
    label_width = max(label_width, 16)

    for label, value in lines:
        print(f"  {label:<{label_width}}  {value}")

    # Network gets special multi-line treatment
    if net_lines:
        first = net_lines[0]
        print(f"  {'Network':<{label_width}}  {first}")
        padding = " " * (label_width + 4)
        for extra in net_lines[1:]:
            print(f"{padding}{extra}")

    print(f"{separator}\n")
