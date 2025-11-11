# proxyapp/tasks.py
import socket
import threading
import logging
from django.utils import timezone
from .models import PLCConfig
logger = logging.getLogger('proxyapp')

PROXY_BIND_HOST = "0.0.0.0"
PROXY_BIND_PORT = 5020

PLC_HOST = "192.168.0.108"   # або IP іншої VM, де працює твій plc_modbus_server.py
PLC_PORT = 1502           # порт твого тестового PLC


# ---------- TCP сервер (слухає програмістів) ----------
def handle_client_connection(conn, addr):
    """
    Приймає Modbus TCP пакет, зберігає у БД, не пересилає одразу.
    """
    try:
        data = conn.recv(4096)
        if not data:
            return

        hexdata = data.hex()
        logger.info("📥 Received from %s:%s → %s", addr[0], addr[1], hexdata)

        from .models import Command
        cmd = Command.objects.create(
            payload={'raw': hexdata}, 
            status='pending',
            created_at=timezone.now()
        )
        logger.info("💾 Saved Command id=%s (pending)", cmd.id)

        conn.sendall(b'') 
    except Exception as e:
        logger.exception("Client handling failed: %s", e)
    finally:
        conn.close()


def start_proxy_server():
    """
    Простий TCP сервер на 5020 — приймає пакети від клієнтів.
    """
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind((PROXY_BIND_HOST, PROXY_BIND_PORT))
    server.listen(5)
    logger.info("🚀 Proxy listening on %s:%s", PROXY_BIND_HOST, PROXY_BIND_PORT)

    while True:
        conn, addr = server.accept()
        t = threading.Thread(target=handle_client_connection, args=(conn, addr), daemon=True)
        t.start()


def start_proxy_server_threaded():
    """
    Фонова версія для Django AppConfig.ready()
    """
    t = threading.Thread(target=start_proxy_server, daemon=True, name="ProxyServer")
    t.start()
    logger.info("✅ Proxy server thread started in background")
    return t


def send_to_plc(cmd):
    try:
        hexdata = None
        if cmd.payload and isinstance(cmd.payload, dict) and 'raw' in cmd.payload:
            hexdata = cmd.payload['raw']
        elif cmd.payload_raw:
            hexdata = cmd.payload_raw

        if not hexdata:
            raise ValueError("No payload data found for command")

        raw_bytes = bytes.fromhex(hexdata)
        logger.info("Sending to PLC %s:%s — %s", PLC_HOST, PLC_PORT, raw_bytes.hex())

        with socket.create_connection((PLC_HOST, PLC_PORT), timeout=5) as s:
            s.sendall(raw_bytes)
            response = s.recv(4096)

        cmd.status = 'sent'
        cmd.sent_at = timezone.now()
        cmd.sent_result = response.hex()
        cmd.save()

        logger.info("Sent to PLC, got response: %s", response.hex())
        return True

    except Exception as e:
        logger.exception("send_to_plc failed: %s", e)
        cmd.status = 'failed'
        cmd.sent_result = str(e)
        cmd.save()
        return False
