from django.apps import AppConfig
import os
import threading
import logging

logger = logging.getLogger(__name__)

class ProxyappConfig(AppConfig):
    name = 'proxyapp'
    verbose_name = "Proxy App"

    def ready(self):
        """
        Викликається коли Django завершив ініціалізацію. Тут стартуємо
        proxy server у окремому фоному потоці — тільки в реальному
        процесі runserver (не у первинному процесі автоперезавантажувача).
        """
        # запобігаємо запуску двічі з автоперезавантажувачем
        if os.environ.get('RUN_MAIN') != 'true':
            logger.debug("Not main run (RUN_MAIN != true) — пропускаємо старт proxy")
            return

        try:
            from .tasks import start_proxy_server_threaded
        except Exception as e:
            logger.exception("Cannot import start_proxy_server_threaded: %s", e)
            return

        # запускаємо фонова нитка (daemon), щоб закрилася автоматично при завершенні процесу
        t = threading.Thread(target=start_proxy_server_threaded, daemon=True, name="ProxyServerThread")
        t.start()
        logger.info("Proxy server thread started (daemon).")
