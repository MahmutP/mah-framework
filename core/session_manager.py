# Framework'ün oturum (session) yönetiminden sorumlu modül.
# Bağlantı kurulan hedef sistemlerle (exploit sonrası) olan etkileşimleri merkezi olarak yönetir.

import contextlib
import threading
import time
from typing import Any


class SessionManager:
    """
    Oturum (Session) Yönetim Sınıfı.

    Bu sınıf, framework tarafından açılan tüm aktif bağlantıları izler.
    Reverse shell, bind shell veya diğer iletişim kanalları birer 'oturum' olarak burada saklanır.
    """

    def __init__(self) -> None:
        """
        SessionManager başlatıcı.
        """
        # Aktif oturumları tutan sözlük.
        # Key: Session ID (int), Value: Oturum bilgilerini içeren sözlük.
        self.sessions: dict[int, Any] = {}

        # Bir sonraki oturuma verilecek ID numarası. 1'den başlar.
        self.next_session_id = 1

        # Thread güvenliği (Thread Safety) için kilit mekanizması.
        # Birden fazla handler aynı anda oturum eklemeye çalışırsa veri karışıklığını önler.
        self.lock = threading.Lock()

    def add_session(
        self, handler_instance: Any, connection_info: dict[str, Any]
    ) -> int:
        """
        Yeni bir oturumu sisteme kaydeder.
        Bir handler (dinleyici) başarılı bir bağlantı aldığında bu metodu çağırır.

        Args:
            handler_instance: Bağlantıyı yöneten handler nesnesi (örn: ShellHandler).
            connection_info (Dict): Bağlantı detayları (IP, Port, Tür vb.).

        Returns:
            int: Yeni oluşturulan oturumun benzersiz ID'si.
        """
        # Kilidi al (başka thread'lerin araya girmesini engelle)
        with self.lock:
            session_id = self.next_session_id

            # Oturum bilgilerini sözlüğe kaydet
            self.sessions[session_id] = {
                "id": session_id,
                "handler": handler_instance,  # Oturumu yöneten nesne (komut göndermek için kullanılır)
                "info": connection_info,  # Bağlantı bilgileri (gösterim için)
                "status": "Active",  # Oturum durumu
                "type": connection_info.get("type", "Generic"),  # Oturum türü
                # Metadata
                "connected_at": time.time(),
                "last_active": time.time(),
            }

            # Bir sonraki ID'yi hazırla
            self.next_session_id += 1

        # Eklentilere (plugin) haber ver — kilit DIŞINDA: plugin geri çağrısı
        # SessionManager'a tekrar girerse self-deadlock olmasın (remove_session
        # ve shutdown_all ile aynı desen).
        try:
            from core.hooks import HookType
            from core.shared_state import shared_state

            if shared_state.plugin_manager:
                shared_state.plugin_manager.trigger_hook(
                    HookType.ON_SESSION_OPEN,
                    session_id=session_id,
                    info=connection_info,
                )
        except Exception:
            pass

        return session_id

    def remove_session(self, session_id: int) -> None:
        """
        Belirtilen oturumu listeden siler ve yalnızca o istemci bağlantısını kapatır.

        Multi-client handler'da dinleyiciyi ayakta tutmak için handler.stop()
        çağrılmaz; tüm dinleyiciyi kapatmak için shutdown_all() kullanılır.
        """
        with self.lock:
            session = self.sessions.pop(session_id, None)
            if session is None:
                return
            handler = session.get("handler")

        # Kilit dışında kapat — clients_lock ile deadlock olmasın
        if handler is not None:
            close_client = getattr(handler, "close_client", None)
            if callable(close_client):
                with contextlib.suppress(BaseException):
                    close_client(session_id)

        try:
            from core.hooks import HookType
            from core.shared_state import shared_state

            if shared_state.plugin_manager:
                shared_state.plugin_manager.trigger_hook(
                    HookType.ON_SESSION_CLOSE, session_id=session_id
                )
        except Exception:
            pass

    def get_session(self, session_id: int) -> dict[str, Any] | None:
        """
        ID'si verilen oturumun bilgilerini döndürür.
        """
        # Kilit altında oku: handler thread'leri aynı anda sessions'ı değiştirebilir.
        with self.lock:
            return self.sessions.get(session_id)

    def get_all_sessions(self) -> dict[int, Any]:
        """
        Aktif tüm oturumları döndürür.
        'sessions' komutu tarafından listeleme yapmak için kullanılır.
        """
        # Kopya döndür: çağıran dict üzerinde dönerken başka thread ekleme/silme
        # yaparsa 'dictionary changed size during iteration' hatası olmasın.
        with self.lock:
            return dict(self.sessions)

    def update_session_activity(self, session_id: int) -> None:
        """
        Belirtilen oturumun son aktivite zamanını günceller.
        """
        with self.lock:
            if session_id in self.sessions:
                self.sessions[session_id]["last_active"] = time.time()

    def shutdown_all(self) -> None:
        """
        Tüm aktif oturumları güvenli bir şekilde kapatır ve listeyi temizler.
        Framework kapanırken çağrılır.

        Handler.stop() ağ I/O'su (uzak shell'e "exit" + soket kapatma) yaptığı
        için kilit DIŞINDA çağrılır: aksi halde yavaş/yanıt vermeyen bir istemci
        kapanışı kilitliyken bloklayabilir. Aynı handler birden fazla oturumu
        yönetiyorsa (multi-client) yalnızca bir kez durdurulur.
        """
        with self.lock:
            sessions = list(self.sessions.items())
            self.sessions.clear()

        stopped_handlers: set[int] = set()
        for session_id, session in sessions:
            handler = session.get("handler")
            if handler is not None and id(handler) not in stopped_handlers:
                stopped_handlers.add(id(handler))
                try:
                    if hasattr(handler, "stop"):
                        handler.stop()
                except Exception:
                    pass

            try:
                from core.hooks import HookType
                from core.shared_state import shared_state

                if shared_state.plugin_manager:
                    shared_state.plugin_manager.trigger_hook(
                        HookType.ON_SESSION_CLOSE, session_id=session_id
                    )
            except Exception:
                pass
