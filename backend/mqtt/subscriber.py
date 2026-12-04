import json
import logging
import os
import threading

import paho.mqtt.client as mqtt
from pydantic import ValidationError

from models.mqtt_message import MqttTelemetryMessage
from mqtt.buffer import TelemetryBuffer

logger = logging.getLogger(__name__)
MAX_MQTT_PAYLOAD_BYTES = 64 * 1024

class MqttSubscriber:
    """Paho network-loop owner; callbacks only validate and append telemetry."""

    def __init__(
        self,
        buffer: TelemetryBuffer,
        host: str | None = None,
        port: int | None = None,
        topic: str | None = None,
        client_id: str | None = None,
        client_factory=None,
    ):
        self.buffer = buffer
        self.host = host or os.getenv("MQTT_HOST", "localhost")
        self.port = port or int(os.getenv("MQTT_PORT", "1883"))
        self.topic = topic or os.getenv("MQTT_TOPIC", "ottrumai/telemetry")
        self.client_id = client_id or os.getenv("MQTT_CLIENT_ID", "ottrumai-api")
        self._client_factory = client_factory or mqtt.Client
        self._client = None
        self._started = False
        self._connected = False
        self._lock = threading.Lock()

    def start(self) -> None:
        with self._lock:
            if self._started:
                return
            client = self._client_factory(
                mqtt.CallbackAPIVersion.VERSION2,
                client_id=self.client_id,
                protocol=mqtt.MQTTv311,
            )
            client.on_connect = self._on_connect
            client.on_disconnect = self._on_disconnect
            client.on_message = self._on_message
            client.reconnect_delay_set(min_delay=1, max_delay=30)
            self._client = client
            self._started = True
        try:
            client.connect_async(self.host, self.port, keepalive=30)
            client.loop_start()
        except Exception:
            with self._lock:
                self._started = False
                self._client = None
                self._connected = False
            try:
                client.disconnect()
            except Exception:
                logger.exception("Error cleaning up a failed MQTT connection start")
            try:
                client.loop_stop()
            except Exception:
                logger.exception("Error stopping a failed MQTT network loop start")
            raise

    def stop(self) -> None:
        with self._lock:
            if not self._started:
                return
            client = self._client
            self._started = False
            self._connected = False
            self._client = None
        try:
            client.disconnect()
        except Exception:
            logger.exception("Error while disconnecting the MQTT client")
        finally:
            try:
                client.loop_stop()
            except Exception:
                logger.exception("Error while stopping the MQTT network loop")

    def status(self) -> dict:
        with self._lock:
            return {
                "enabled": self._started,
                "connected": self._connected,
                "host": self.host,
                "port": self.port,
                "topic": self.topic,
            }

    def _on_connect(self, client, userdata, flags, reason_code, properties=None):
        if getattr(reason_code, "is_failure", False):
            with self._lock:
                self._connected = False
            logger.warning("MQTT broker rejected connection: %s", reason_code)
            return
        with self._lock:
            self._connected = True
        result, _ = client.subscribe(self.topic, qos=1)
        if result != mqtt.MQTT_ERR_SUCCESS:
            logger.error("Unable to subscribe to MQTT topic %s (code %s)", self.topic, result)

    def _on_disconnect(self, client, userdata, disconnect_flags=None,
                       reason_code=None, properties=None):
        with self._lock:
            self._connected = False
        if reason_code and getattr(reason_code, "is_failure", False):
            logger.warning("MQTT disconnected: %s", reason_code)

    def _on_message(self, client, userdata, mqtt_message) -> None:
        payload = mqtt_message.payload
        if len(payload) > MAX_MQTT_PAYLOAD_BYTES:
            self.buffer.record_malformed()
            logger.warning("Discarded oversized MQTT payload (%d bytes)", len(payload))
            return
        try:
            decoded = json.loads(payload.decode("utf-8"))
            message = MqttTelemetryMessage.model_validate(decoded)
        except (
            UnicodeDecodeError,
            json.JSONDecodeError,
            ValidationError,
            TypeError,
            ValueError,
        ) as exc:
            self.buffer.record_malformed()
            logger.warning("Discarded malformed MQTT telemetry: %s", exc)
            return
        self.buffer.add(message)
