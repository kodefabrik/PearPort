import sys
import time
import socket
import asyncio
import logging
import threading
import subprocess

from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass, field
from typing import Optional

from flask import Blueprint, jsonify, request

from pymobiledevice3.usbmux import list_devices
from pymobiledevice3.cli.mounter import auto_mount
from pymobiledevice3.lockdown import create_using_usbmux, create_using_tcp, get_mobdev2_lockdowns
from pymobiledevice3.pair_records import get_preferred_pair_record, create_pairing_records_cache_folder
from pymobiledevice3.services.amfi import AmfiService
from pymobiledevice3.exceptions import DeviceHasPasscodeSetError, NoDeviceConnectedError
from pymobiledevice3.remote.remote_service_discovery import RemoteServiceDiscoveryService
from pymobiledevice3.remote.utils import stop_remoted_if_required, resume_remoted_if_required, get_rsds
from pymobiledevice3.remote.tunnel_service import (
    create_core_device_tunnel_service_using_rsd,
    get_remote_pairing_tunnel_services,
    start_tunnel,
    create_core_device_tunnel_service_using_remotepairing,
    get_core_device_tunnel_services,
    CoreDeviceTunnelProxy,
)
from pymobiledevice3.osu.os_utils import get_os_utils
from pymobiledevice3.bonjour import DEFAULT_BONJOUR_TIMEOUT
from pymobiledevice3.pair_records import get_remote_pairing_record_filename, get_preferred_pair_record
from pymobiledevice3.common import get_home_folder

from src.utils import can_create_tunnel, run_coroutine

try:
    from pymobiledevice3.cli.remote import cli_install_wetest_drivers
except ImportError:
    def cli_install_wetest_drivers():
        pass

logger = logging.getLogger("PearPort")

device_bp = Blueprint('device', __name__)

TUNNEL_PRIVILEGE_ERROR = (
    "PearPort needs root access to connect to devices on iOS 17 or later. "
    "Quit PearPort and start it again with sudo."
)


@dataclass
class DeviceState:
    udid: Optional[str] = None
    ios_version: Optional[str] = None
    connection_type: Optional[str] = None
    rsd_host: Optional[str] = None
    rsd_port: Optional[str] = None
    rsd_data_map: dict = field(default_factory=dict)
    wifi_address: Optional[str] = None
    wifi_port: Optional[int] = None
    lockdown: object = None
    location: Optional[str] = None
    terminate_tunnel: bool = False
    tunnel_error: Optional[str] = None
    location_session: object = None
    pair_record: object = None
    wifihost: Optional[str] = None
    timeout: float = DEFAULT_BONJOUR_TIMEOUT


# Module-level singleton
state = DeviceState()

OSUTILS = get_os_utils()


def is_major_version_17_or_greater(version_string):
    try:
        major_version = int(version_string.split('.')[0])
        return major_version >= 17
    except (ValueError, IndexError):
        return False


def is_major_version_less_than_16(version_string):
    try:
        major_version = int(version_string.split('.')[0])
        return major_version < 16
    except (ValueError, IndexError):
        return False


def version_check(version_string):
    try:
        version_parts = version_string.split('.')
        major_version = int(version_parts[0])
        minor_version = int(version_parts[1]) if len(version_parts) > 1 else 0

        if major_version == 17 and 0 <= minor_version <= 3:
            if sys.platform == 'win32':
                logger.info("Windows Driver Install Required")
            return True
        else:
            return False
    except (ValueError, IndexError) as e:
        logger.error(f"Driver check error: {e}")
        return False


def get_devices_with_retry(max_attempts=10):
    if sys.platform == 'win32':
        logger.info(f"iOS Version: {state.ios_version}")
        if version_check(state.ios_version):
            logger.info("Windows Driver Install Required")
            cli_install_wetest_drivers()
    for attempt in range(1, max_attempts + 1):
        try:
            devices = run_coroutine(get_rsds(state.timeout))
            if devices:
                return devices
            else:
                logger.warning(f"Attempt {attempt}: No devices found")
        except Exception as e:
            logger.warning(f"Attempt {attempt}: Error occurred - {e}")
        time.sleep(1)
    raise RuntimeError("No devices found after multiple attempts. Ensure you are running PearPort as sudo/Administrator.")


def get_wifi_with_retry(max_attempts=10):
    for attempt in range(1, max_attempts + 1):
        try:
            logger.info("Discovering Wifi Devices - This may take a while...")
            devices = run_coroutine(get_remote_pairing_tunnel_services(state.timeout))
            if devices:
                if state.udid:
                    for device in devices:
                        if device.remote_identifier == state.udid:
                            logger.info(f"Device found with udid: {state.udid}.")
                            state.wifi_address = device.hostname
                            state.wifi_port = device.port
                            return device
                else:
                    return devices
            else:
                logger.warning(f"Attempt {attempt}: No devices found")
        except Exception as e:
            logger.warning(f"Attempt {attempt}: Error occurred - {e}")
        time.sleep(1)
    raise RuntimeError("No devices found after multiple attempts.")


def check_pair_record(udid):
    logger.info(f"Connection Type: {state.connection_type}")
    home = get_home_folder()
    logger.info(f"Pair Record Home: {home}")
    filename = get_remote_pairing_record_filename(udid)
    logger.info(f"Pair Record File: {filename}")
    state.pair_record = get_preferred_pair_record(udid, home)
    return state.pair_record


def check_developer_mode(udid, connection_type):
    try:
        logger.info("Check Developer Mode")

        async def _check():
            if state.wifihost:
                pair_record = None
                real_udid = state.udid or udid
                if real_udid:
                    try:
                        cache_folder = create_pairing_records_cache_folder()
                        pair_record = await get_preferred_pair_record(real_udid, cache_folder)
                    except Exception:
                        pass
                lockdown = await create_using_tcp(
                    hostname=state.wifihost, identifier=real_udid, pair_record=pair_record
                )
            else:
                lockdown = await create_using_usbmux(udid, connection_type=connection_type, autopair=True)
            return await lockdown.get_developer_mode_status()

        result = run_coroutine(_check())
        logger.info(f"Developer Mode: {result}")
        return bool(result)
    except subprocess.CalledProcessError:
        return False


def enable_developer_mode(udid, connection_type):
    check_pair_record(udid)
    home = get_home_folder()

    if connection_type == "Network":
        if state.pair_record is None:
            logger.error("Network: No Pair Record Found. Please use a USB cable first.")
            return False, "No Pair Record Found. Please use a USB cable first to create a pair record"

    async def _enable():
        ld = await create_using_usbmux(udid, connection_type=connection_type, autopair=True, pairing_records_cache_folder=home)
        await AmfiService(ld).enable_developer_mode()

    try:
        run_coroutine(_enable())
        logger.info("Enable complete, mount developer image...")
        mount_developer_image_internal()
    except DeviceHasPasscodeSetError:
        msg = "Error: Device has a passcode set. Please temporarily remove the passcode and run PearPort again."
        logger.error(msg)
        return False, msg

    return True, None


def mount_developer_image_internal():
    async def _mount():
        ld = await create_using_usbmux(state.udid, autopair=True)
        logger.info(f"mount lockdown: {ld}")
        await auto_mount(ld)
    run_coroutine(_mount())


def check_rsd_data(timeout=30):
    """Wait for the tunnel thread to publish its address, or to fail."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if state.rsd_host is not None and state.rsd_port is not None:
            return True
        if state.tunnel_error is not None:
            return False
        time.sleep(0.1)
    return False


def finish_tunnel_connect():
    """Wait for the tunnel and build the response. Only a working tunnel is cached."""
    if not check_rsd_data():
        state.terminate_tunnel = True
        error = state.tunnel_error or "Timed out waiting for the device tunnel"
        logger.error(f"Tunnel not established: {error}")
        return jsonify({'error': f"Could not create the device tunnel: {error}"}), 500

    logger.info(f"RSD Data: {state.rsd_host}:{state.rsd_port}")
    rsd_data = {"host": state.rsd_host, "port": state.rsd_port}
    state.rsd_data_map.setdefault(state.udid, {})[state.connection_type] = rsd_data
    return jsonify({'rsd_data': rsd_data})


# --- Tunnel functions ---

@asynccontextmanager
async def open_tunnel(tunnel):
    """Open a pymobiledevice3 tunnel, and make sure it really ends when closed.

    pymobiledevice3 reads the TUN interface in a thread. On Linux, closing the
    interface doesn't interrupt that read, so the thread and the interface stay
    until a packet happens to arrive, which can take minutes and blocks exiting.
    Sending a packet into the closed tunnel ends the read right away.
    """
    address = None
    try:
        async with tunnel as tunnel_result:
            address = tunnel_result.address
            yield tunnel_result
    finally:
        if sys.platform == 'linux' and address:
            with suppress(OSError), socket.socket(socket.AF_INET6, socket.SOCK_DGRAM) as sock:
                sock.sendto(b'', (address, 9))  # Port 9 is "discard"


def run_tunnel(service_provider):
    try:
        run_coroutine(start_quic_tunnel(service_provider))
    except Exception as e:
        logger.error(f"QUIC tunnel thread error: {e}", exc_info=True)
        state.tunnel_error = str(e) or type(e).__name__


def start_tunnel_thread(service_provider):
    state.terminate_tunnel = False
    state.tunnel_error = None
    thread = threading.Thread(target=run_tunnel, args=(service_provider,))
    thread.start()


async def start_quic_tunnel(service_provider):
    logger.info("Start USB QUIC tunnel")
    stop_remoted_if_required()
    service = await create_core_device_tunnel_service_using_rsd(service_provider, autopair=True)
    async with open_tunnel(service.start_quic_tunnel()) as tunnel_result:
        resume_remoted_if_required()
        logger.info(f"QUIC Address: {tunnel_result.address}")
        logger.info(f"QUIC Port: {tunnel_result.port}")
        state.rsd_host = tunnel_result.address
        state.rsd_port = str(tunnel_result.port)
        while not state.terminate_tunnel:
            await asyncio.sleep(.5)


def run_tcp_tunnel(service_provider):
    try:
        run_coroutine(start_tcp_tunnel(service_provider))
    except Exception as e:
        logger.error(f"TCP tunnel thread error: {e}", exc_info=True)
        state.tunnel_error = str(e) or type(e).__name__


def start_tcp_tunnel_thread(service_provider):
    state.terminate_tunnel = False
    state.tunnel_error = None
    thread = threading.Thread(target=run_tcp_tunnel, args=(service_provider,))
    thread.start()


async def start_tcp_tunnel(service_provider):
    logger.info("Start USB TCP tunnel")
    stop_remoted_if_required()
    lockdown = await create_using_usbmux(state.udid, autopair=True)
    service = await CoreDeviceTunnelProxy.create(lockdown)
    async with open_tunnel(service.start_tcp_tunnel()) as tunnel_result:
        logger.info(f"TCP Address: {tunnel_result.address}")
        logger.info(f"TCP Port: {tunnel_result.port}")
        state.rsd_host = tunnel_result.address
        state.rsd_port = str(tunnel_result.port)
        while not state.terminate_tunnel:
            await asyncio.sleep(.5)


def start_wifi_tunnel_thread():
    state.terminate_tunnel = False
    state.tunnel_error = None
    thread = threading.Thread(target=run_wifi_tunnel)
    thread.start()


def run_wifi_tunnel():
    try:
        if version_check(state.ios_version):
            run_coroutine(start_wifi_quic_tunnel())
        else:
            run_coroutine(start_wifi_tcp_tunnel())
    except Exception as e:
        logger.error(f"Error in run_wifi_tunnel: {e}", exc_info=True)
        state.tunnel_error = str(e) or type(e).__name__


async def start_wifi_tcp_tunnel():
    logger.info("Start Wifi TCP Tunnel")
    stop_remoted_if_required()
    if state.wifihost:
        pair_record = None
        if state.udid:
            try:
                cache_folder = create_pairing_records_cache_folder()
                pair_record = await get_preferred_pair_record(state.udid, cache_folder)
            except Exception:
                pass
        lockdown = await create_using_tcp(hostname=state.wifihost, identifier=state.udid, pair_record=pair_record)
    else:
        lockdown = await create_using_usbmux(state.udid)
    service = await CoreDeviceTunnelProxy.create(lockdown)
    async with open_tunnel(service.start_tcp_tunnel()) as tunnel_result:
        resume_remoted_if_required()
        logger.info(f'RSD Address: {tunnel_result.address}')
        logger.info(f'RSD Port: {tunnel_result.port}')
        state.rsd_host = tunnel_result.address
        state.rsd_port = str(tunnel_result.port)
        while not state.terminate_tunnel:
            await asyncio.sleep(.5)


async def start_wifi_quic_tunnel():
    logger.info("Start Wifi QUIC Tunnel")
    stop_remoted_if_required()
    service = await create_core_device_tunnel_service_using_remotepairing(
        state.udid, state.wifi_address, state.wifi_port
    )
    async with open_tunnel(service.start_quic_tunnel()) as tunnel_result:
        resume_remoted_if_required()
        logger.info(f'RSD Address: {tunnel_result.address}')
        logger.info(f'RSD Port: {tunnel_result.port}')
        state.rsd_host = tunnel_result.address
        state.rsd_port = str(tunnel_result.port)
        while not state.terminate_tunnel:
            await asyncio.sleep(.5)


# --- Routes ---

@device_bp.route('/list_devices')
def py_list_devices():
    try:
        connected_devices = {}
        try:
            all_devices = run_coroutine(list_devices())
        except Exception as e:
            logger.warning(f"usbmux list_devices failed: {e}")
            all_devices = []
        logger.info(f"Raw Devices: {all_devices}")

        if state.wifihost:
            udid = state.udid
            logger.info(f"Wifi requested to {state.wifihost}")
            pair_record = None
            if udid:
                try:
                    cache_folder = create_pairing_records_cache_folder()
                    pair_record = run_coroutine(get_preferred_pair_record(udid, cache_folder))
                    logger.info(f"Found pair record for {udid}")
                except Exception as e:
                    logger.warning(f"Could not load pair record for {udid}: {e}")
            lockdown = run_coroutine(create_using_tcp(hostname=state.wifihost, identifier=udid, pair_record=pair_record))
            info = lockdown.short_info
            try:
                run_coroutine(lockdown.set_enable_wifi_connections(True))
            except Exception:
                pass
            # TCP lockdown returns hostname as Identifier — override with real UDID
            if udid:
                info['Identifier'] = udid
            elif info.get('UniqueDeviceID'):
                info['Identifier'] = info['UniqueDeviceID']
            info['wifiState'] = True
            info['ConnectionType'] = 'Network'
            connection_type = "Manual Wifi"

            if udid in connected_devices:
                if connection_type in connected_devices[udid]:
                    connected_devices[udid][connection_type].append(info)
                else:
                    connected_devices[udid][connection_type] = [info]
            else:
                connected_devices[udid] = {connection_type: [info]}

        for device in all_devices:
            udid = device.serial
            connection_type = device.connection_type

            async def _get_device_info(u, ct):
                ld = await create_using_usbmux(u, connection_type=ct, autopair=True)
                i = ld.short_info
                try:
                    wifi = await ld.get_enable_wifi_connections()
                except Exception:
                    wifi = False
                if not wifi:
                    try:
                        await ld.set_enable_wifi_connections(True)
                    except Exception:
                        pass
                    wifi = True
                return i, wifi

            info, wifi_connection_state = run_coroutine(_get_device_info(udid, connection_type))
            info['wifiState'] = wifi_connection_state

            if connection_type == "Network":
                connection_type = "Wifi"

            if udid in connected_devices:
                if connection_type in connected_devices[udid]:
                    connected_devices[udid][connection_type].append(info)
                else:
                    connected_devices[udid][connection_type] = [info]
            else:
                connected_devices[udid] = {connection_type: [info]}

        logger.info(f"Connected Devices: {connected_devices}")
        return jsonify(connected_devices)

    except ConnectionAbortedError as e:
        logger.error(f"ConnectionAbortedError: {e}")
        return jsonify({'error': str(e)}), 500
    except Exception as e:
        logger.error(f"list_devices exception: {e}")
        return jsonify({'error': str(e)}), 500


@device_bp.route('/connect_device', methods=['POST'])
def connect_device():
    data = request.get_json()
    logger.info(f"Connect Device Data: {data}")

    state.udid = data.get('udid', None)
    state.connection_type = data.get('connType')

    if state.udid in state.rsd_data_map:
        if state.connection_type in state.rsd_data_map[state.udid]:
            rsd_data = state.rsd_data_map[state.udid][state.connection_type]
            state.rsd_host = rsd_data['host']
            state.rsd_port = rsd_data['port']
            logger.info("RSD already created. Reusing connection")
            return jsonify({'rsd_data': rsd_data})

    if is_major_version_17_or_greater(data.get('ios_version') or '') and not can_create_tunnel():
        logger.error(TUNNEL_PRIVILEGE_ERROR)
        return jsonify({'error': TUNNEL_PRIVILEGE_ERROR}), 403

    if not check_developer_mode(state.udid, state.connection_type):
        return jsonify({'developer_mode_required': 'True'})

    if state.connection_type == "USB":
        return _connect_usb(data)
    elif state.connection_type in ("Network", "Manual"):
        check_pair_record(state.udid)
        if state.pair_record is None:
            logger.error("No Pair Record Found")
            return jsonify({"Error": "No Pair Record Found"}), 400
        return _connect_wifi(data)
    else:
        return jsonify({"error": "No matching connection type"}), 400


def _connect_usb(data):
    try:
        state.udid = data.get('udid', None)
        state.ios_version = data.get('ios_version')
        state.connection_type = data.get('connType')
        state.rsd_host = None
        state.rsd_port = None

        if state.ios_version and is_major_version_17_or_greater(state.ios_version):
            logger.info("iOS 17+ detected")

            if version_check(state.ios_version):
                try:
                    devices = get_devices_with_retry()
                    rsd = [d for d in devices if d.udid == state.udid]
                    if rsd:
                        rsd = rsd[0]
                    start_tunnel_thread(rsd)
                except RuntimeError as e:
                    logger.error(f"Error: {e}")
                    return jsonify({'error': 'No Devices Found'}), 500
            else:
                state.lockdown = run_coroutine(create_using_usbmux(state.udid, autopair=True))
                logger.info(f"Create Lockdown {state.lockdown}")
                start_tcp_tunnel_thread(state.lockdown)

            return finish_tunnel_connect()

        elif state.ios_version and not is_major_version_17_or_greater(state.ios_version):
            rsd_data = (state.ios_version, state.udid)
            state.lockdown = run_coroutine(create_using_usbmux(state.udid, autopair=True))
            logger.info(f"Lockdown client = {state.lockdown}")
            state.rsd_host, state.rsd_port = rsd_data
            state.rsd_data_map.setdefault(state.udid, {})[state.connection_type] = {
                "host": state.rsd_host, "port": state.rsd_port
            }
            return jsonify({'message': 'iOS version less than 17', 'rsd_data': rsd_data})
        else:
            return jsonify({'error': 'No iOS version present'}), 400
    finally:
        logger.info("Connect USB completed")


def _connect_wifi(data):
    try:
        state.udid = data.get('udid', None)
        state.ios_version = data.get('ios_version')
        state.connection_type = data.get('connType')

        if state.ios_version and is_major_version_17_or_greater(state.ios_version):
            logger.info("iOS 17+ detected")

            if state.wifihost:
                # Manual wifi (e.g. hotspot) — skip Bonjour discovery
                logger.info(f"Manual wifi mode — skipping Bonjour discovery, using {state.wifihost}")
                state.wifi_address = state.wifihost
                state.wifi_port = None
            elif version_check(state.ios_version):
                try:
                    get_wifi_with_retry()
                except RuntimeError as e:
                    logger.error(f"Error: {e}")
                    return jsonify({'error': 'No Devices Found'}), 500

            state.rsd_host = None
            state.rsd_port = None
            start_wifi_tunnel_thread()

            return finish_tunnel_connect()

        elif state.ios_version and not is_major_version_17_or_greater(state.ios_version):
            rsd_data = (state.ios_version, state.udid)
            if state.wifihost:
                pair_record = None
                if state.udid:
                    try:
                        cache_folder = create_pairing_records_cache_folder()
                        pair_record = run_coroutine(get_preferred_pair_record(state.udid, cache_folder))
                    except Exception:
                        pass
                state.lockdown = run_coroutine(
                    create_using_tcp(hostname=state.wifihost, identifier=state.udid, pair_record=pair_record)
                )
            else:
                state.lockdown = run_coroutine(
                    create_using_usbmux(state.udid, connection_type=state.connection_type, autopair=True)
                )
            logger.info(f"Lockdown client = {state.lockdown}")
            state.rsd_data_map.setdefault(state.udid, {})[state.connection_type] = {
                "host": state.rsd_host, "port": state.rsd_port
            }
            return jsonify({'message': 'iOS version less than 17', 'rsd_data': rsd_data})
        else:
            return jsonify({'error': 'No iOS version present'}), 400
    finally:
        logger.info("Connect Wifi completed")


@device_bp.route('/stop_tunnel', methods=['POST'])
def stop_tunnel_route():
    logger.info("stop tunnel thread")
    state.terminate_tunnel = True
    return jsonify({"success": True, "message": "Tunnel stopped"})


@device_bp.route('/disconnect', methods=['POST'])
def disconnect_route():
    logger.info("Disconnect: clearing cached RSD data and stopping tunnel")
    # Clear the cached RSD map so reconnect creates a fresh tunnel
    if state.udid and state.udid in state.rsd_data_map:
        state.rsd_data_map.pop(state.udid, None)
    state.rsd_host = None
    state.rsd_port = None
    # Restore real GPS while the tunnel is still up
    if state.location_session is not None:
        state.location_session.stop()
    state.terminate_tunnel = True
    return jsonify({"success": True, "message": "Disconnected"})


@device_bp.route('/enable_developer_mode', methods=['POST'])
def enable_developer_mode_route():
    try:
        data = request.get_json()
        state.udid = data.get('udid', None)
        success, error_message = enable_developer_mode(state.udid, state.connection_type)
        if success:
            return jsonify({'success': True, 'udid': state.udid})
        else:
            return jsonify({'error': error_message}), 400
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@device_bp.route('/mount_developer_image', methods=['POST'])
def mount_developer_image_route():
    try:
        mount_developer_image_internal()
        return jsonify({"success": True, "message": "Developer image mounted successfully"})
    except Exception as e:
        return jsonify({'error': str(e)}), 500
