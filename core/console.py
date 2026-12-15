# Terminal tabanlı kullanıcı arayüzünü (Console UI) yöneten modül.
# prompt_toolkit kütüphanesi kullanılarak zengin bir etkileşim deneyimi sunar:
# - Otomatik tamamlama
# - Komut geçmişi (History)
# - Klavye kısayolları (Key bindings)
# - Renklendirilmiş çıktı

import datetime
import os
import shutil
import sys
import time
from typing import Any

from prompt_toolkit import (
    PromptSession,  # Kullanıcıdan girdi almak için oturum yönetimi
)
from prompt_toolkit.auto_suggest import (
    AutoSuggestFromHistory,  # Geçmişten gelen komutları silik bir şekilde önermek için
)
from prompt_toolkit.formatted_text import (
    HTML,  # Prompt metnini HTML benzeri etiketlerle biçimlendirmek için
)
from prompt_toolkit.history import (
    FileHistory,  # Komut geçmişini dosyada tutmak için (Kalıcı)
)
from prompt_toolkit.key_binding import KeyBindings  # Özel klavye tuş kombinasyonları
from prompt_toolkit.styles import Style  # Terminaldeki renk ve stilleri tanımlamak için
from rich import print

from core import logger
from core.command_manager import CommandManager
from core.completer import CLICompleter  # Özel tamamlama mantığı
from core.cont import DEFAULT_TERMINAL_WIDTH
from core.hooks import HookType
from core.module_manager import ModuleManager

# Framework'ün diğer bileşenleri
from core.shared_state import shared_state

MAX_HISTORY_LINES = 2000
_PROMPT_UNSET = object()

# Prompt hataları art arda bu sayıya ulaşırsa oturum kapatılır. Aksi halde
# (ör. event loop kapanmışsa) döngü saniyede binlerce kez hata loglayıp
# disk/log dosyalarını şişirir.
MAX_CONSECUTIVE_PROMPT_ERRORS = 5
PROMPT_RETRY_DELAY_SECONDS = 0.25


def _trim_history_file(history_file: str, max_lines: int = MAX_HISTORY_LINES) -> None:
    """Büyük .mah_history dosyasını son N satıra indirger (prompt gecikmesini keser)."""
    try:
        if not os.path.exists(history_file):
            return
        with open(history_file, encoding="utf-8", errors="ignore") as f:
            lines = f.readlines()
        if len(lines) <= max_lines:
            return
        with open(history_file, "w", encoding="utf-8") as f:
            f.writelines(lines[-max_lines:])
    except OSError:
        pass


class Console:
    """
    Ana Konsol Sınıfı.
    Kullanıcı ile framework arasındaki etkileşimi yöneten döngüyü (REPL - Read-Eval-Print Loop) barındırır.
    """

    def __init__(
        self,
        command_manager: CommandManager,
        module_manager: ModuleManager,
        context: Any = None,
    ) -> None:
        """
        Konsol nesnesini başlatır ve gerekli bileşenleri hazırlar.

        Args:
            command_manager (CommandManager): Komutları işlemek için gerekli yönetici.
            module_manager (ModuleManager): Modüllerle ilgili işlemler için gerekli yönetici.
            context (Any, optional): AppContext örneği (DI için).
        """
        self.command_manager = command_manager
        self.module_manager = module_manager
        self._context = context
        self._prompt_cache_key: Any = _PROMPT_UNSET
        self._prompt_cache: HTML | None = None

        # Komut geçmişini başlat (Kalıcı olarak dosyada tutulur)
        # Framework root dizinini bul (core klasörünün bir üstü)
        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        history_file = os.path.join(base_dir, ".mah_history")
        _trim_history_file(history_file, max_lines=2000)
        self.history = FileHistory(history_file)

        # Otomatik tamamlama nesnesini oluştur
        self.completer = CLICompleter(command_manager, module_manager)

        # Prompt oturumunu yapılandır
        self.session = self._create_session()

        # Konsol döngüsünün çalışıp çalışmadığını kontrol eden bayrak
        self.running = True

        # shutdown() yalnızca bir kez tam çalışsın diye idempotent bayrak.
        # running'e bağlanamaz: EOF/ardışık hatalar running'i zaten False yapar,
        # bu durumda finally'deki shutdown() kapanış adımlarını atlardı.
        self._shutdown_done = False

    def _create_session(self) -> PromptSession:
        """
        prompt_toolkit oturumunu (session) oluşturur ve yapılandırır.
        Stiller, tuş atamaları ve tamamlama ayarları burada yapılır.

        Returns:
            PromptSession: Hazırlanan oturum nesnesi.
        """
        bindings = KeyBindings()

        # Ctrl+C tuş kombinasyonu için özel işlem
        @bindings.add("c-c")
        def _(event: Any) -> None:
            """
            Kullanıcı Ctrl+C'ye bastığında çalışacak fonksiyon.
            Normal terminal davranışının aksine, uygulamayı kapatmak yerine
            sadece o anki satırı temizler (SIGINT iptali).
            """
            # Prompt üzerindeyken Ctrl+C sadece girdiyi temizlemelidir.
            # event.app.current_buffer.text = '' ile satır içeriği silinir.
            event.app.current_buffer.text = ""
            # İsteğe bağlı olarak kullanıcıya bilgi verilebilir:
            # print("Girdi temizlendi.")

        # Oturumu başlat ve ayarları uygula
        return PromptSession(
            history=self.history,  # Geçmiş yönetimi (Artık FileHistory)
            auto_suggest=AutoSuggestFromHistory(),  # Geçmişten öneriler (sağ ok ile tamamlama)
            completer=self.completer,  # Tab ile tamamlama mantığı
            key_bindings=bindings,  # Tuş atamaları
            style=Style.from_dict(
                {
                    # Otomatik tamamlama menüsünün renkleri
                    "completion-menu.completion": "bg:#008888 #ffffff",  # Seçili olmayan öğe
                    "completion-menu.completion.current": "bg:#00aaaa #000000",  # Seçili öğe
                    "scrollbar.arrow": "bg:#00aaaa #000000",
                    "scrollbar.background": "bg:#003333",
                    "scrollbar.button": "bg:#00aaaa",
                }
            ),
        )

    def _get_prompt_string(self) -> HTML:
        """
        Kullanıcıya gösterilecek komut istemi (prompt) metnini dinamik olarak oluşturur.
        Modül seçimi değişmedikçe cache'lenir.
        """
        selected_module = shared_state.get_selected_module()
        cache_key = selected_module.Path if selected_module else None
        if cache_key == self._prompt_cache_key and self._prompt_cache is not None:
            return self._prompt_cache

        if selected_module:
            module_path = selected_module.Path
            prompt = HTML(
                f'<u>mahmut</u> (<style fg="ansired">{module_path}</style>) > '
            )
        else:
            prompt = HTML("<u>mahmut</u> > ")

        self._prompt_cache_key = cache_key
        self._prompt_cache = prompt
        return prompt

    def get_terminal_width(self) -> int:
        """
        Mevcut terminal penceresinin genişliğini (sütun sayısı) döndürür.
        Çıktıları hizalamak için kullanılır.

        Returns:
            int: Sütun sayısı (genişlik). Başarısız olursa varsayılan değeri döner.
        """
        try:
            return shutil.get_terminal_size().columns
        except OSError:
            # Terminal boyutu alınamazsa (örn: pipe içine yazılıyorsa) varsayılanı kullan.
            print(
                f"Terminal genişliği alınamadı, varsayılan {DEFAULT_TERMINAL_WIDTH} kullanılıyor."
            )
            return DEFAULT_TERMINAL_WIDTH

    def _handle_input(self, user_input: str) -> None:
        """
        Kullanıcıdan alınan ham metin girdisini işler.

        Bu metod, Kullanıcı Arayüzü (UI) ile İş Mantığı (Logic) arasındaki köprüdür.
        Console sınıfı 'ne zaman' komut çalıştırılacağını bilir,
        CommandManager ise 'nasıl' çalıştırılacağını bilir.

        Args:
            user_input (str): Kullanıcının enter tuşuna bastığında gönderdiği satır.
        """
        processed_line = user_input.strip()

        # Boş satırları (sadece enter) ve yorum satırlarını (# ile başlayan) yoksay.
        if not processed_line or processed_line.startswith("#"):
            return

        # Komutun çalıştırılması için CommandManager'a devret.
        self.command_manager.execute_command(processed_line)

    def start(self) -> None:
        """
        Konsol döngüsünü (Main Loop) başlatan ana metod.

        Görevleri:
        1. Prompt'u ekrana basmak.
        2. Kullanıcı girdisini beklemek.
        3. Girdiyi alıp işleyiciye göndermek.
        4. Hataları (Ctrl+C, EOF) yakalamak.

        TTY yoksa (pipe, CI, `-x` ile boş stdin) prompt_toolkit hiç
        çalıştırılmaz; satırlar doğrudan stdin'den okunur. Böylece sonsuz
        hata döngüsü ve log şişmesi oluşmaz.
        """
        if not self.running:
            return

        logger.info("Konsol başlatıldı")

        if not self._stdin_is_interactive():
            self._run_non_interactive()
            return

        consecutive_errors = 0
        while self.running:
            try:
                # Kullanıcıdan girdi al (Bloklayıcı işlem)
                line = self.session.prompt(self._get_prompt_string())
                consecutive_errors = 0

                # Girdiyi işle
                self._handle_input(line)

            except EOFError:
                # Kullanıcı Ctrl+D tuşuna bastığında (End Of File)
                print("EOF algılandı, uygulamadan çıkılıyor.")
                logger.info("EOF algılandı, uygulama kapatılıyor")
                self.running = False
            except KeyboardInterrupt:
                # Kullanıcı Ctrl+C tuşuna bastığında (genellikle prompt session içinde yakalanır ama burası güvenlik ağıdır)
                print("Klavye kesintisi algılandı (Ctrl+C).")
                logger.info("Klavye kesintisi (Ctrl+C)")
            except Exception as exc:
                consecutive_errors += 1
                if consecutive_errors == 1:
                    # İlk hatada tam kayıt; sonrakiler kısa tutulur (log şişmesin).
                    print(
                        "[bold red]Beklenmedik hata:[/bold red] Konsol döngüsünde hata oluştu."
                    )
                    logger.exception("Konsol döngüsünde beklenmedik hata")
                else:
                    logger.debug(
                        f"Konsol döngüsü hatası tekrarlandı "
                        f"({consecutive_errors}/{MAX_CONSECUTIVE_PROMPT_ERRORS}): {exc!r}"
                    )

                if consecutive_errors >= MAX_CONSECUTIVE_PROMPT_ERRORS:
                    print(
                        "[bold red]Konsol döngüsü art arda hata verdi.[/bold red] "
                        "Oturum kapatılıyor."
                    )
                    logger.error(
                        f"Konsol döngüsü {consecutive_errors} kez art arda hata verdi; "
                        "oturum kapatılıyor"
                    )
                    self.running = False
                else:
                    # Busy-loop'u engelle: tekrar denemeden önce kısa bekleme.
                    time.sleep(PROMPT_RETRY_DELAY_SECONDS * consecutive_errors)

    @staticmethod
    def _stdin_is_interactive() -> bool:
        """Stdin gerçek bir terminal mi? (prompt_toolkit yalnızca o zaman çalışır)"""
        try:
            return bool(sys.stdin) and sys.stdin.isatty()
        except (AttributeError, ValueError, OSError):
            return False

    def _run_non_interactive(self) -> None:
        """TTY yokken komutları stdin'den satır satır okuyup çalıştırır."""
        logger.info("TTY yok; etkileşimsiz (pipe) modda çalışılıyor")
        try:
            for raw_line in sys.stdin:
                if not self.running:
                    break
                self._handle_input(raw_line)
        except (OSError, ValueError, KeyboardInterrupt):
            # Kapalı/boş stdin: sessizce normal çıkışa geç.
            pass

    def shutdown(self) -> None:
        """
        Konsolu güvenli bir şekilde kapatmak için çağrılır.
        Kapanış hook'larını tetikler ve döngüyü sonlandırır.
        """
        if self._shutdown_done:  # Kapanış adımları zaten çalıştıysa tekrar etme
            return
        self._shutdown_done = True

        # Otomatik kayıt kontrolü
        if shared_state.is_recording and shared_state.recorded_commands:
            timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"autosave_{timestamp}.rc"
            print("[bold yellow]Uyarı:[/bold yellow] Kayıt bitirilmeden çıkış yapıldı.")
            print(
                f"Komutlar otomatik olarak '[bold cyan]{filename}[/bold cyan]' dosyasına kaydediliyor..."
            )

            # Record komutunu 'stop' parametresiyle çağırarak kaydetme işlemini yap
            self.command_manager.execute_command(f"record stop {filename}")

        self.running = False

        # Eklentilere kapanış sinyali gönder (ON_SHUTDOWN hook)
        if shared_state.plugin_manager:
            shared_state.plugin_manager.trigger_hook(HookType.ON_SHUTDOWN)

        # Tüm iletişim oturumlarını ve arka plan handler dinleyicilerini durdur
        if shared_state.session_manager:
            shared_state.session_manager.shutdown_all()

        logger.info("Konsol kapatılıyor")
        print("Konsol kapatıldı.")
