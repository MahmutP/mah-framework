<div align="center">

# 🚀 Mah Framework

**A Powerful, Modular, and Extensible CLI Framework for Python.**
**Python ile Geliştirilmiş, Modüler ve Genişletilebilir CLI Çatısı**

[![Python Version](https://img.shields.io/badge/python-3.10%2B-blue?style=for-the-badge&logo=python)](https://www.python.org/)
[![License](https://img.shields.io/badge/license-Apache%202.0-green?style=for-the-badge)](LICENSE)
[![Maintenance](https://img.shields.io/badge/maintained-yes-brightgreen?style=for-the-badge)](https://github.com/MahmutP/mah-framework/graphs/commit-activity)
[![Type Checked: mypy](https://img.shields.io/badge/type%20checked-mypy-blue?style=for-the-badge)](https://mypy-lang.org/)
[![Linter: ruff](https://img.shields.io/badge/linter-ruff-%23261230?style=for-the-badge)](https://docs.astral.sh/ruff/)
![Tests](https://img.shields.io/badge/tests-630%20collected-blue?style=for-the-badge)

[🇬🇧 English](#-english) | [🇹🇷 Türkçe](#-türkçe)

</div>

---

<a name="-english"></a>
## 🇬🇧 English

**Mah Framework** is a modular Command Line Interface (CLI) framework written in Python. Built on modern terminal libraries such as `rich` and `prompt_toolkit`, it provides a flexible infrastructure for adding your own commands, modules, payloads and plugins.

### ⚖️ Ethical Use & Disclaimer

Mah Framework is built for **authorized security testing, education, and research only**. It intentionally ships **without real-world exploits** — the bundled modules are proof-of-concept and learning material. Use it only on systems you own or have explicit written permission to test. You are solely responsible for complying with all applicable laws; the author assumes no liability for misuse or damage.

### ✨ Key Features

*   **🧩 Modular Architecture**: Easily extend functionality with a plug-and-play approach using `modules/` and `commands/` directories.
*   **🎨 Modern UI**: Beautiful, readable, and colorful terminal outputs powered by the `rich` library.
*   **🌈 Dynamic Banner**: Randomly generated, colorful ASCII banners using `pyfiglet` and `rich`, featuring a curated list of readable fonts.
*   **🧠 Intelligent Interaction**: Auto-completion, history navigation, and advanced input handling via `prompt_toolkit`.
    *   `Tab`: Auto-completion
    *   `Ctrl+R`: Reverse search in history
    *   `Up/Down Arrow`: Navigate previous commands
*   **💾 Persistent History**: Command history is saved locally (`.mah_history`) and preserved across sessions.
*   **📝 Comprehensive Logging**: Powered by `loguru`, this system tracks application events, errors, and command executions in `config/logs/` with automatic rotation and retention.
*   **🛠️ System Utilities**: Includes tools for cache cleaning and log management (`pycache_sil.sh`).
*   **🌐 Network Ready**: Built-in support for libraries like `psutil` for network and system management tasks.
*   **🛡️ Type Checked & Tested**: `core/` and `commands/` are checked with `mypy`; 630 tests are collected with `pytest`. Coverage is **not measured yet** (no CI workflow).

### 📊 Project Statistics
*   **25** Commands (including `repo`, `download`, `checkupdate`, `plugins`)
*   **69** Module files (Payloads, Recon, Scanners, Post-Exploitation)
*   **630** tests collected with `pytest --collect-only -q` (coverage not yet measured)
*   **Plugins System**, **Remote Repositories**, **Chimera Agent Builder** & **Advanced Logging**

### 💡 Development Note
The initial version of this project was developed entirely without AI assistance. The current version has been evolved using the **Antigravity IDE**, where AI enhanced the project based on the original codebase I wrote.

### 📦 Available Modules
Mah Framework comes with built-in modules across various categories:
*   **Exploit**: `vsftpd_234_backdoor` ...
*   **Auxiliary**: `scanner/port_scanner`, `scanner/http_dir_buster`, [`recon/github_tracker`](docs/GITHUB_TRACKER.md), `scanner/vsftpd_234_scanner` ...
*   **Forensics**: [`forensics/metadata_extractor`](docs/METADATA_MODULES.md), [`forensics/metadata_cleaner`](docs/METADATA_MODULES.md)
*   **Payloads**: `python/chimera`, `python/shell_reverse_tcp`, `linux/bash_reverse_tcp`, `php/reverse_tcp`, `java/jsp_reverse_tcp`, `windows/powershell_reverse_tcp`, `mahpreter/reverse_http`, `mahpreter/reverse_dns` ...
*   **Handler**: `exploit/multi/handler` (Unified Listener)
*   **Example**: `hash_generator`, `toplama` ...
*   **Plugins**: `Audit Logger`, `Session Notifier`, `Resource Monitor` ...

Full catalog: **[Modules Catalog](docs/MODULES.md)** · Plugins: **[Plugin Guide](docs/PLUGIN_GUIDE.md)**.

### 📚 Documentation

Central index: **[docs/README.md](docs/README.md)**

| Guide | Description |
| ----- | ----------- |
| [Quick Start](docs/QUICKSTART.md) | Install and first workflow |
| [Commands Reference](docs/COMMANDS.md) | All built-in CLI commands |
| [Architecture](docs/ARCHITECTURE.md) | Core components and data flow |
| [Modules Catalog](docs/MODULES.md) | Built-in modules by category |
| [Payloads Guide](docs/PAYLOADS.md) | Payload generation and sessions |
| [Chimera User Guide](docs/CHIMERA_USER_GUIDE.md) | Chimera agent usage |
| [Plugin Guide](docs/PLUGIN_GUIDE.md) | Hook system and plugins |
| [Repo & Download](docs/REPO_AND_DOWNLOAD.md) | Remote module repositories |
| [Developer Guide](docs/DEVELOPER_GUIDE.md) | Create modules, plugins, commands |
| [Macro / Resource Files](docs/usage_guide_macro.md) | Record and replay `.rc` scripts |

### 📂 Project Structure

```text
mah-framework/
├── core/             # Core framework engine (managers, console, logger)
├── commands/         # Standard CLI commands (e.g., help, exit)
├── modules/          # External modules
├── plugins/          # System plugins
├── config/           # Configuration files and logs
│   └── logs/         # Application log files
├── docs/             # User & developer documentation
├── main.py           # Application entry point
├── pycache_sil.sh    # Maintenance script (cache & log cleaner)
├── requirements.txt  # Python dependencies
└── README.md         # Project overview
```

### 🛠️ Installation

> **Requirements: Python 3.10+ (verified on 3.14).** The code evaluates PEP 604 unions (`str | None`) and built-in generics (`list[str]`) at import time, and pinned dependencies `pytest==9.0.2` / `Pillow==12.0.0` require ≥3.10. Python 3.8/3.9 are **not supported**. The pinned `pyinstaller==6.19.0` currently declares `<3.15`, so use 3.10–3.14 for the full toolchain.

1.  **Clone the Repository**
    ```bash
    git clone https://github.com/MahmutP/mah-framework.git
    cd mah-framework
    ```

2.  **Create a Virtual Environment (Recommended)**
    ```bash
    python3 -m venv venv
    source venv/bin/activate  # Windows: venv\Scripts\activate
    ```

3.  **Install Dependencies**
    ```bash
    pip install -r requirements.txt
    ```

### 💻 Usage

Start the framework by running the main script:

```bash
python3 main.py
```

**Startup Options:**
```bash
python3 main.py -q              # Quiet mode (no banner)
python3 main.py -r script.rc    # Run resource file at startup
python3 main.py -x "cmd1; cmd2"  # Execute commands directly
python3 main.py -q -r script.rc # Combine options
```

**Direct Command Execution (-x):**
Run commands without creating a file, separate multiple commands with semicolons:
```bash
python3 main.py -x "use example/hash_generator; set TEXT hello; run"
python3 main.py -q -x "banner; help"
```

**Port Target Scanner Usage:**
```bash
use auxiliary/scanner/port_scanner
set RHOST 192.168.1.1
set RPORTS 20-80,443,8080
run
```

**Handler (Listener) Usage:**
```bash
use exploit/multi/handler
set PAYLOAD payloads/python/chimera/generate
set LPORT 4444
set BACKGROUND false
run
```

Once inside the interactive shell, you can use built-in commands. Type `help` to see available commands or use `Tab` for auto-completion.

**Resource Files (.rc):**
Automate tasks using resource files, similar to Metasploit:
```bash
# From command line:
python3 main.py -r attack.rc

# Inside console:
mahmut > resource attack.rc
```

**Macro Recording:**
Record your commands to create a resource file automatically:
```bash
mahmut > record start           # Start recording
mahmut > show options           # Run commands...
mahmut > record stop my_macro   # Stop and save to my_macro.rc
```

**Maintenance:**
Use the included script to clean up `__pycache__` directories and old log files:
```bash
chmod +x pycache_sil.sh
./pycache_sil.sh      # Interactive mode (prompts for confirmation)
./pycache_sil.sh -y   # Auto-confirm all prompts (no interaction)
```

**Update Check:**
Regularly check for updates to get the latest features and security fixes:
```bash
mahmut > checkupdate
```
> ⚠️ **Important:** Run `checkupdate` periodically to ensure you're using the latest version.

### 🖥️ Session Management
Mah Framework includes a built-in session manager to handle multiple active connections (shells, payloads). Dead peer connections (for example when a Chimera payload process exits) are detected and removed from the session list automatically. The **Session Notifier** plugin prints open/close alerts and can log them under `config/logs/sessions.log`.

```bash
mahmut > sessions -l            # List active sessions
mahmut > sessions -i 1          # Interact with session 1
mahmut > sessions -k 1          # Kill session 1
mahmut > plugins list           # Built-in plugins (Audit / Session Notifier / …)
```

### 🤝 Contributing
Contributions are welcome! Please fork the repository, create a feature branch, and submit a Pull Request.

Start here: **[docs/README.md](docs/README.md)** → **[Quick Start](docs/QUICKSTART.md)**  
**Developers**: [Developer Guide](docs/DEVELOPER_GUIDE.md) · [Architecture](docs/ARCHITECTURE.md) · [Plugin Guide](docs/PLUGIN_GUIDE.md)  
**Users**: [Commands](docs/COMMANDS.md) · [Modules](docs/MODULES.md) · [Payloads](docs/PAYLOADS.md) · [Chimera](docs/CHIMERA_USER_GUIDE.md)

### 🧪 Running Tests
Ensure high code quality by running the test suite:
```bash
pip install -r requirements.txt  # Install pytest and other deps
pytest                           # Run all tests
```

---

<a name="-türkçe"></a>
## 🇹🇷 Türkçe

**Mah Framework**, Python ile geliştirilmiş, modüler yapıya sahip ve kolayca genişletilebilir bir Komut Satırı Arayüzü (CLI) çatısıdır. `rich` ve `prompt_toolkit` gibi modern araçlarla güçlendirilmiş bu yapı; kendi komutlarınızı, modüllerinizi, payload'larınızı ve eklentilerinizi ekleyebileceğiniz esnek bir altyapı sunar.

### ⚖️ Etik Kullanım & Sorumluluk Reddi

Mah Framework yalnızca **yetkili güvenlik testleri, eğitim ve araştırma** amacıyla geliştirilmiştir. Bilinçli olarak **gerçek exploit içermez** — sunulan modüller kavram kanıtı (PoC) ve öğrenme materyalidir. Yalnızca size ait olan ya da test etmek için açık yazılı izniniz bulunan sistemlerde kullanın. Tüm yasal sorumluluk kullanıcıya aittir; yazar, kötüye kullanım veya oluşabilecek zararlardan sorumlu tutulamaz.

### ✨ Özellikler

*   **🧩 Modüler Mimari**: `modules/` ve `commands/` klasörleri sayesinde yeni özellikleri tak-çıkar mantığıyla ekleyin; modüller çalışma anında yüklenip kaldırılabilir.
*   **🎨 Modern Arayüz**: `rich` kütüphanesi ile renklendirilmiş, okunaklı ve şık terminal çıktıları.
*   **🌈 Dinamik Banner**: `pyfiglet` ve `rich` kullanılarak oluşturulan, okunabilir fontlardan seçilen rastgele ve renkli ASCII bannerlar.
*   **🧠 Akıllı Etkileşim**: `prompt_toolkit` desteği ile otomatik tamamlama ve komut geçmişi.
    *   `Tab`: Otomatik tamamlama
    *   `Ctrl+R`: Geçmişte arama yapma
    *   `Yukarı/Aşağı Ok`: Önceki komutlara gitme
*   **💾 Kalıcı Geçmiş**: Komut geçmişi kaydedilir ve oturumlar arası korunur (`.mah_history`).
*   **📝 Kapsamlı Loglama**: `loguru` ile güçlendirilmiş bu sistem, uygulama olaylarını, hataları ve komutları `config/logs/` altında kayıt altına alır; otomatik rotasyon ve saklama özelliklerine sahiptir.
*   **🛠️ Sistem Araçları**: Gereksiz önbellek ve eski log dosyalarını temizlemek için hazır bakım aracı (`pycache_sil.sh`).
*   **🌐 Ağ Hazırlığı**: Ağ ve sistem yönetimi için `psutil` gibi kütüphane destekleri.
*   **🛡️ Tip Kontrolü ve Testler**: `core/` ve `commands/` `mypy` ile kontrol edilir; `pytest` ile 630 test toplanır. Kod kapsamı **henüz ölçülmüyor** (CI workflow yok).

### 📊 Proje İstatistikleri
*   **25** Komut (yeni eklenenler: `repo`, `download`, `checkupdate`, `plugins`, `reload`)
*   **69** Modül dosyası (Payload'lar, Keşif, Tarayıcılar, Post-Exploitation)
*   `pytest --collect-only -q` ile **630** test toplandı (kapsam ölçülmüyor)
*   **Plugin Sistemi**, **Uzak Depo (Repository) Yöneticisi**, **Chimera Agent Builder** & **Gelişmiş Loglama**

### 💡 Geliştirme Notu
Bu projenin ilk hali tamamen yapay zeka desteği olmaksızın geliştirilmiştir. Şimdiki hali ise **Antigravity IDE** kullanılarak, benim yazdığım orijinal kodlar temel alınarak yapay zeka desteği ile geliştirilmiştir.

### 📦 Mevcut Modüller
Mah Framework, çeşitli kategorilerde yerleşik modüllerle gelir:
*   **Exploit**: `vsftpd_234_backdoor` ...
*   **Auxiliary**: `scanner/port_scanner`, `scanner/http_dir_buster`, [`recon/github_tracker`](docs/GITHUB_TRACKER.md), `scanner/vsftpd_234_scanner` ...
*   **Forensics**: [`forensics/metadata_extractor`](docs/METADATA_MODULES.md), [`forensics/metadata_cleaner`](docs/METADATA_MODULES.md)
*   **Payloads**: `python/chimera`, `python/shell_reverse_tcp`, `linux/bash_reverse_tcp`, `php/reverse_tcp`, `java/jsp_reverse_tcp`, `windows/powershell_reverse_tcp`, `mahpreter/reverse_http`, `mahpreter/reverse_dns` ...
*   **Handler**: `exploit/multi/handler` (Unified Listener)
*   **Example**: `hash_generator`, `toplama` ...
*   **Plugins**: `Audit Logger`, `Session Notifier`, `Resource Monitor` ...

Tam katalog: **[Modül Kataloğu](docs/MODULES.md)** · Pluginler: **[Plugin Rehberi](docs/PLUGIN_GUIDE.md)**.

### 📚 Dokümantasyon

Merkezi indeks: **[docs/README.md](docs/README.md)**

| Rehber | Açıklama |
| ------ | -------- |
| [Hızlı Başlangıç](docs/QUICKSTART.md) | Kurulum ve ilk iş akışı |
| [Komut Referansı](docs/COMMANDS.md) | Tüm yerleşik CLI komutları |
| [Mimari](docs/ARCHITECTURE.md) | Çekirdek bileşenler ve veri akışı |
| [Modül Kataloğu](docs/MODULES.md) | Kategoriye göre yerleşik modüller |
| [Payloads Rehberi](docs/PAYLOADS.md) | Payload üretimi ve oturumlar |
| [Chimera Kullanım Rehberi](docs/CHIMERA_USER_GUIDE.md) | Chimera ajan kullanımı |
| [Plugin Rehberi](docs/PLUGIN_GUIDE.md) | Hook sistemi ve pluginler |
| [Repo ve Download](docs/REPO_AND_DOWNLOAD.md) | Uzak modül depoları |
| [Geliştirici Rehberi](docs/DEVELOPER_GUIDE.md) | Modül, plugin ve komut yazma |
| [Makro / Resource Dosyaları](docs/usage_guide_macro.md) | `.rc` kaydetme ve oynatma |

### 📂 Proje Yapısı

```text
mah-framework/
├── core/             # Framework çekirdek dosyaları (yöneticiler, konsol, logger)
├── commands/         # Standart CLI komutları (örn: help, exit)
├── modules/          # Harici modüller
├── plugins/          # Sistem pluginleri
├── config/           # Ayar dosyaları ve loglar
│   └── logs/         # Uygulama logları
├── docs/             # Kullanıcı ve geliştirici dokümantasyonu
├── main.py           # Uygulamanın giriş noktası
├── pycache_sil.sh    # Bakım betiği (önbellek ve log temizleyici)
├── requirements.txt  # Gerekli Python kütüphaneleri
└── README.md         # Proje özeti
```

### 🛠️ Kurulum

> **Gereksinim: Python 3.10+ (3.14'te doğrulandı).** Kod, içe aktarma sırasında PEP 604 birleşimlerini (`str | None`) ve yerleşik jenerikleri (`list[str]`) değerlendirir; sabitlenen `pytest==9.0.2` ve `Pillow==12.0.0` da ≥3.10 ister. Python 3.8/3.9 **desteklenmez**. Sabitlenen `pyinstaller==6.19.0` şu an `<3.15` bildiriyor; tam araç zinciri için 3.10–3.14 kullanın.

1.  **Projeyi Klonlayın**
    ```bash
    git clone https://github.com/MahmutP/mah-framework.git
    cd mah-framework
    ```

2.  **Sanal Ortam Oluşturun (Önerilen)**
    ```bash
    python3 -m venv venv
    source venv/bin/activate  # Windows: venv\Scripts\activate
    ```

3.  **Kütüphaneleri Yükleyin**
    ```bash
    pip install -r requirements.txt
    ```

### 💻 Kullanım

Framework'ü başlatmak için `main.py` dosyasını çalıştırın:

```bash
python3 main.py
```

**Başlangıç Seçenekleri:**
```bash
python3 main.py -q              # Sessiz mod (banner gösterilmez)
python3 main.py -r script.rc    # Başlangıçta resource dosyası çalıştır
python3 main.py -x "cmd1; cmd2" # Komutları doğrudan çalıştır
python3 main.py -q -r script.rc # Seçenekleri birleştir
```

**Doğrudan Komut Çalıştırma (-x):**
Dosya oluşturmadan komutları çalıştırın, birden fazla komut için noktalı virgül kullanın:
```bash
python3 main.py -x "use example/hash_generator; set TEXT merhaba; run"
python3 main.py -q -x "banner; help"
```

**Port Tarayıcı Kullanımı:**
```bash
use auxiliary/scanner/port_scanner
set RHOST 192.168.1.1
set RPORTS 20-80,443,8080
run
```

**Handler (Dinleyici) Kullanımı:**
```bash
use exploit/multi/handler
set PAYLOAD payloads/python/chimera/generate
set LPORT 4444
set BACKGROUND false
run
```

Uygulama başladığında modern bir komut satırı sizi karşılayacaktır. `help` yazarak mevcut komutları listeleyebilir veya `Tab` tuşu ile otomatik tamamlamayı kullanabilirsiniz.

**Resource Dosyaları (.rc):**
Metasploit benzeri resource dosyaları ile görevleri otomatikleştirin:
```bash
# Komut satırından:
python3 main.py -r saldiri.rc

# Konsol içinden:
mahmut > resource saldiri.rc
```

**Makro Kayıt (Macro Recording):**
Yaptığınız işlemleri kaydedip otomatik olarak `.rc` dosyasına dönüştürün:
```bash
mahmut > record start           # Kaydı başlat
mahmut > show options           # Komutları çalıştır...
mahmut > record stop makrom     # Durdur ve makrom.rc olarak kaydet
```

**Bakım:**
Geliştirme artığı `__pycache__` klasörlerini ve eski log dosyalarını temizlemek için:
```bash
chmod +x pycache_sil.sh
./pycache_sil.sh      # Etkileşimli mod (onay sorar)
./pycache_sil.sh -y   # Tüm onayları otomatik kabul eder (etkileşimsiz)
```

**Güncelleme Kontrolü:**
En son özellikleri ve güvenlik yamalarını almak için düzenli olarak güncelleme kontrolü yapın:
```bash
mahmut > checkupdate
```
> ⚠️ **Önemli:** En son sürümü kullandığınızdan emin olmak için `checkupdate` komutunu düzenli olarak çalıştırın.

### 🖥️ Oturum Yönetimi (Sessions)
Mah Framework, birden fazla aktif bağlantıyı (shell, payload) yönetmek için dahili bir oturum yöneticisi içerir. Karşı taraf (ör. bir Chimera payload süreci) öldüğünde bağlantı otomatik algılanır ve session listesinden düşülür. **Session Notifier** eklentisi açılış/kapanış bildirimlerini konsola basar; isteğe bağlı log: `config/logs/sessions.log`.

```bash
mahmut > sessions -l            # Aktif oturumları listele
mahmut > sessions -i 1          # 1 numaralı oturuma bağlan (etkileşim)
mahmut > sessions -k 1          # 1 numaralı oturumu sonlandır
mahmut > plugins list           # Yerleşik pluginler (Audit / Session Notifier / …)
```

### 🤝 Katkıda Bulunma
Bu proje açık kaynaklıdır ve katkılara açıktır. Lütfen projeyi fork'layın, yeni bir branch oluşturun ve Pull Request gönderin.

Başlangıç: **[docs/README.md](docs/README.md)** → **[Hızlı Başlangıç](docs/QUICKSTART.md)**  
**Geliştiriciler**: [Geliştirici Rehberi](docs/DEVELOPER_GUIDE.md) · [Mimari](docs/ARCHITECTURE.md) · [Plugin Rehberi](docs/PLUGIN_GUIDE.md)  
**Kullanıcılar**: [Komutlar](docs/COMMANDS.md) · [Modüller](docs/MODULES.md) · [Payloads](docs/PAYLOADS.md) · [Chimera](docs/CHIMERA_USER_GUIDE.md)

### 🧪 Testleri Çalıştırma
Kod kalitesini korumak için testleri çalıştırın:
```bash
pip install -r requirements.txt  # pytest ve diğer bağımlılıkları yükle
pytest                           # Tüm testleri çalıştır
```

---

<div align="center">

*Geliştirici / Developer: [MahmutP](https://github.com/MahmutP)* 
*License: Apache 2.0*

</div>
