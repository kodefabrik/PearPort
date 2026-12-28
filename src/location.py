import asyncio
import logging
import threading

from contextlib import asynccontextmanager

from flask import Blueprint, jsonify, request

from pymobiledevice3.services.dvt.dvt_secure_socket_proxy import DvtSecureSocketProxyService
from pymobiledevice3.services.dvt.instruments.location_simulation import LocationSimulation
from pymobiledevice3.remote.remote_service_discovery import RemoteServiceDiscoveryService

from src.device import state, is_major_version_17_or_greater, mount_developer_image_internal
from src.utils import run_coroutine

logger = logging.getLogger("PearPort")

location_bp = Blueprint('location', __name__)

POLL_INTERVAL = 0.05  # Seconds between checks for a new position
REPLY_TIMEOUT = 5     # Seconds the device has to confirm a position
START_TIMEOUT = 15    # Seconds to connect and confirm the first position
STOP_TIMEOUT = 8      # Seconds to restore real GPS and disconnect

_session_lock = threading.Lock()


def current_device():
    """Identify the connected device and tunnel. A session only works for the pair it was opened on."""
    rsd_data = state.rsd_data_map.get(state.udid, {}).get(state.connection_type)
    if rsd_data is None:
        raise RuntimeError("No device connected")
    return state.udid, state.ios_version, rsd_data['host'], rsd_data['port']


@asynccontextmanager
async def open_simulation(device):
    _, ios_version, host, port = device
    if is_major_version_17_or_greater(ios_version):
        async with RemoteServiceDiscoveryService((host, port)) as rsd:
            async with DvtSecureSocketProxyService(rsd) as dvt:
                yield LocationSimulation(dvt)
    else:
        async with DvtSecureSocketProxyService(lockdown=state.lockdown) as dvt:
            simulation = LocationSimulation(dvt)
            await simulation.clear()
            yield simulation


class LocationSession:
    """One connection to the device, kept open while spoofing, that every new position goes through.

    The device drops the simulated location when the connection closes, and stops
    answering when too many are open, so there must only ever be one.
    """

    def __init__(self, device, position):
        self.device = device
        self.error = None
        self.cleared = False
        self._position = position
        self._lock = threading.Lock()
        self._ended = False
        self._stopping = threading.Event()
        self._started = threading.Event()
        self._thread = threading.Thread(target=self._run, name='location-session')
        self._thread.start()

    def move(self, position):
        """Send a new position. Returns False if the session is over and a new one is needed."""
        with self._lock:
            if self._ended or self._stopping.is_set():
                return False
            self._position = position
            return True

    def wait_until_started(self):
        """Block until the device confirms the first position. Raises if it never does."""
        if not self._started.wait(START_TIMEOUT):
            raise RuntimeError("Timed out waiting for the device")
        if self.error:
            raise RuntimeError(self.error)

    def stop(self):
        """Restore real GPS and disconnect. Returns whether the device was told to restore it."""
        self._stopping.set()
        self._thread.join(STOP_TIMEOUT)
        return self.cleared

    def _run(self):
        try:
            run_coroutine(self._simulate())
        except Exception as e:
            self.error = str(e) or type(e).__name__
            logger.error(f"Error setting location: {self.error}")
        finally:
            with self._lock:
                self._ended = True
            self._started.set()

    async def _simulate(self):
        while not self._stopping.is_set():
            sent = None
            try:
                async with asyncio.timeout(START_TIMEOUT) as deadline:
                    async with open_simulation(self.device) as simulation:
                        deadline.reschedule(None)
                        while not self._stopping.is_set():
                            # Compare identity, so asking for the same place again still resends it
                            position = self._position
                            if position is not sent:
                                await asyncio.wait_for(simulation.set(*position), REPLY_TIMEOUT)
                                if not self._started.is_set():
                                    logger.info("Location Set Successfully")
                                    self._started.set()
                                sent = position
                            await asyncio.sleep(POLL_INTERVAL)
                        deadline.reschedule(asyncio.get_running_loop().time() + REPLY_TIMEOUT)
                        await simulation.clear()
                        self.cleared = True
                        logger.info("Location Cleared Successfully")
            except Exception as e:
                # Reconnect if this connection used to work, for example after the device slept
                if sent is None or self._stopping.is_set():
                    raise
                logger.warning(f"Location session lost, reconnecting: {str(e) or type(e).__name__}")


def send_location(position):
    """Move the device, opening a session if there isn't a working one."""
    device = current_device()
    with _session_lock:
        session = state.location_session
        if session is None or session.device != device or not session.move(position):
            if session is not None:
                session.stop()
            if not is_major_version_17_or_greater(state.ios_version):
                mount_developer_image_internal()
            session = state.location_session = LocationSession(device, position)
    session.wait_until_started()


def stop_session():
    """Stop spoofing. Returns whether an open session restored real GPS."""
    with _session_lock:
        session = state.location_session
    return session is not None and session.stop()


async def clear_location(device):
    async with asyncio.timeout(START_TIMEOUT):
        async with open_simulation(device) as simulation:
            await simulation.clear()
            logger.info("Location Cleared Successfully")


@location_bp.route('/update_location', methods=['POST'])
def update_location():
    data = request.get_json()
    lat = float(data['lat'])
    lng = float(data['lng'])
    state.location = f"{lat} {lng}"
    return jsonify({"success": True, "message": "Location updated successfully"})


@location_bp.route('/set_location', methods=['POST'])
def set_location():
    try:
        if not state.ios_version:
            return jsonify({'error': 'No iOS version present'}), 400
        data = request.get_json(silent=True) or {}
        if 'lat' in data and 'lng' in data:
            state.location = f"{float(data['lat'])} {float(data['lng'])}"
        if not state.location:
            return jsonify({'error': 'No location selected'}), 400
        send_location(state.location.split())
        return jsonify({"success": True, "message": "Location set successfully"})
    except Exception as e:
        return jsonify({'error': str(e) or type(e).__name__}), 500


@location_bp.route('/stop_location', methods=['POST'])
def stop_location():
    try:
        # Without a session, still clear: an earlier run may have left a location set
        if not stop_session() and state.udid in state.rsd_data_map:
            run_coroutine(clear_location(current_device()))
        return jsonify({"success": True, "message": "Location cleared successfully"})
    except Exception as e:
        return jsonify({'error': str(e) or type(e).__name__}), 500
