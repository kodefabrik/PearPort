import time
import asyncio
import logging
import threading

from flask import Blueprint, jsonify, request

from pymobiledevice3.services.dvt.dvt_secure_socket_proxy import DvtSecureSocketProxyService
from pymobiledevice3.services.dvt.instruments.location_simulation import LocationSimulation
from pymobiledevice3.remote.remote_service_discovery import RemoteServiceDiscoveryService

from src.device import state, is_major_version_17_or_greater
from src.utils import run_coroutine

logger = logging.getLogger("PearPort")

location_bp = Blueprint('location', __name__)


async def set_location_thread(latitude, longitude):
    try:
        if state.udid in state.rsd_data_map:
            if state.connection_type in state.rsd_data_map[state.udid]:
                rsd_data = state.rsd_data_map[state.udid][state.connection_type]
                rsd_host = rsd_data['host']
                rsd_port = rsd_data['port']

                logger.info("RSD already created. Reusing connection")

                if state.ios_version and is_major_version_17_or_greater(state.ios_version):
                    async with RemoteServiceDiscoveryService((rsd_host, rsd_port)) as sp_rsd:
                        async with DvtSecureSocketProxyService(sp_rsd) as dvt:
                            await LocationSimulation(dvt).set(latitude, longitude)
                            logger.info("Location Set Successfully")
                            while not state.terminate_location:
                                await asyncio.sleep(0.5)

                elif state.ios_version and not is_major_version_17_or_greater(state.ios_version):
                    async with DvtSecureSocketProxyService(lockdown=state.lockdown) as dvt:
                        await LocationSimulation(dvt).clear()
                        await LocationSimulation(dvt).set(latitude, longitude)
                        logger.info("Location Set Successfully")
                        while not state.terminate_location:
                            await asyncio.sleep(0.5)

                await asyncio.sleep(1)

    except asyncio.CancelledError:
        pass
    except ConnectionResetError as cre:
        if "[Errno 54] Connection reset by peer" in str(cre):
            logger.error("The Set Location buffer is full. Try to 'Stop Location' to clear old connections")
    except Exception as e:
        logger.error(f"Error setting location: {e}")


def start_set_location_thread(latitude, longitude):
    stop_set_location_thread()
    state.terminate_location = False

    location_thread = threading.Thread(
        target=lambda: run_coroutine(set_location_thread(latitude, longitude))
    )
    location_thread.start()

    def check_termination():
        while not state.terminate_location:
            time.sleep(1)
        logger.info("Location Thread Terminated")

    termination_thread = threading.Thread(target=check_termination)
    termination_thread.start()


def stop_set_location_thread():
    state.terminate_location = True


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
        if state.ios_version and is_major_version_17_or_greater(state.ios_version):
            latitude, longitude = state.location.split()
            start_set_location_thread(latitude, longitude)
            return jsonify({"success": True, "message": "Location set successfully"})

        elif state.ios_version and not is_major_version_17_or_greater(state.ios_version):
            latitude, longitude = state.location.split()
            from src.device import mount_developer_image_internal
            mount_developer_image_internal()
            start_set_location_thread(latitude, longitude)
            return jsonify({"success": True, "message": "Location set successfully"})

        else:
            return jsonify({'error': 'No iOS version present'}), 400

    except Exception as e:
        return jsonify({'error': str(e)}), 500


@location_bp.route('/stop_location', methods=['POST'])
def stop_location():
    # Not an async view: Flask would run it on the default loop, not run_coroutine's
    return run_coroutine(clear_location())


async def clear_location():
    try:
        stop_set_location_thread()

        if state.udid in state.rsd_data_map:
            if state.connection_type in state.rsd_data_map[state.udid]:
                rsd_data = state.rsd_data_map[state.udid][state.connection_type]
                rsd_host = rsd_data['host']
                rsd_port = rsd_data['port']

            if state.ios_version and is_major_version_17_or_greater(state.ios_version):
                async with RemoteServiceDiscoveryService((rsd_host, rsd_port)) as sp_rsd:
                    async with DvtSecureSocketProxyService(sp_rsd) as dvt:
                        await LocationSimulation(dvt).clear()
                        logger.info("Location Cleared Successfully")
                return jsonify({"success": True, "message": "Location cleared successfully"})

            elif state.ios_version and not is_major_version_17_or_greater(state.ios_version):
                async with DvtSecureSocketProxyService(lockdown=state.lockdown) as dvt:
                    await LocationSimulation(dvt).clear()
                    logger.info("Location Cleared Successfully")
                return jsonify({"success": True, "message": "Location cleared successfully"})

        return jsonify({"success": True, "message": "Location cleared successfully"})
    except Exception as e:
        return jsonify({'error': str(e)}), 500
