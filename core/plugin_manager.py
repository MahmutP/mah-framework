# Plugin (Eklenti) yaşam döngüsünü ve olay tabanlı hook sistemini yöneten sınıf.
# Framework'ün genişletilebilirliğini sağlayan ana bileşendir.

import importlib.util
from collections.abc import Callable
from pathlib import Path
from typing import Any

from core import logger
from core.code_scanner import print_scan_report, scan_file
from core.hooks import HookType
from core.plugin import BasePlugin
from core.validation_pipeline import ValidationPipeline, print_validation_report


class PluginManager:
    """
    Eklenti Yönetim Sınıfı (PluginManager).

    Bu sınıfın sorumlulukları:
    1. 'plugins/' dizinindeki eklentileri bulmak ve yüklemek.
    2. Eklentileri etkinleştirmek (enable) veya devre dışı bırakmak (disable).
    3. Framework içindeki olaylar tetiklendiğinde (trigger_hook), ilgili eklenti fonksiyonlarını çağırmak.
    """

    def __init__(
        self,
        plugins_dir: str = "plugins",
        use_validation_pipeline: bool = False,
        restricted_exec: bool = False,
    ) -> None:
        """
        Args:
            plugins_dir (str): Eklenti dosyalarının aranacağı dizin. Varsayılan: "plugins".
            use_validation_pipeline (bool): Validation pipeline kullanılsın mı.
            restricted_exec (bool): Kısıtlı çalıştırma modu.
        """
        self.plugins_dir: Path = Path(plugins_dir)

        # Yüklü plugin nesnelerini tutan sözlük (Plugin Adı -> Plugin Instance).
        self.plugins: dict[str, BasePlugin] = {}

        # Hook kayıtlarını tutan yapı.
        # Key: HookType (Örn: PRE_COMMAND)
        # Value: (Öncelik, Fonksiyon) demetlerinin listesi.
        self.hooks: dict[HookType, list[tuple[int, Callable[..., Any]]]] = {
            hook: [] for hook in HookType
        }

        self.use_validation_pipeline = use_validation_pipeline
        self.restricted_exec = restricted_exec
        self._validation_pipeline: ValidationPipeline | None = (
            ValidationPipeline() if use_validation_pipeline else None
        )

    def load_plugins(self) -> None:
        """
        Belirtilen dizindeki tüm eklentileri tarar, belleğe yükler ve başlatır.
        Her plugin için 'on_load' metodunu çağırır ve hook'larını kaydeder.
        """
        # Yeniden yükleme ihtimaline karşı mevcut listeleri temizle.
        self.plugins.clear()
        for hook in self.hooks:
            self.hooks[hook].clear()

        # Plugin dizini yoksa uyarı ver ve çık.
        if not self.plugins_dir.exists():
            logger.warning(f"Plugin klasörü bulunamadı: {self.plugins_dir}")
            return

        # .py dosyalarını gez
        for file_path in self.plugins_dir.glob("*.py"):
            # Paket dosyalarını atla.
            if file_path.name == "__init__.py":
                continue

            plugin_name = file_path.stem

            try:
                # PRE_PLUGIN_LOAD hook tetikle
                self.trigger_hook(
                    HookType.PRE_PLUGIN_LOAD,
                    plugin_name=plugin_name,
                    file_path=str(file_path),
                )

                # 1. Validation Pipeline (opsiyonel)
                if self._validation_pipeline:
                    vresult = self._validation_pipeline.validate_plugin_file(
                        str(file_path), sandbox=self.restricted_exec
                    )
                    if not vresult.is_valid:
                        logger.warning(
                            f"Plugin '{file_path.name}' doğrulamadan geçemedi, yüklenmiyor."
                        )
                        print(
                            f"[bold red]✗ Doğrulama:[/bold red] '{file_path.name}' doğrulamadan geçemedi."
                        )
                        print_validation_report(vresult)
                        continue

                # 2. AST tabanlı statik güvenlik taraması (plugin'ler framework içinde çalışır, strict=True).
                scan_result = scan_file(str(file_path), strict=True)
                if not scan_result.is_safe:
                    logger.warning(
                        f"Plugin '{file_path.name}' tehlikeli kod içeriyor, yüklenmiyor."
                    )
                    print(
                        f"[bold red]✗ Güvenlik:[/bold red] '{file_path.name}' tehlikeli kod içerdiği için atlandı."
                    )
                    print_scan_report(scan_result)
                    continue

                # 3. Modül spesifikasyonu oluştur.
                spec = importlib.util.spec_from_file_location(
                    plugin_name, str(file_path)
                )
                if spec is None or spec.loader is None:
                    logger.warning(f"Plugin spesifikasyonu alınamadı: {file_path}")
                    continue

                # 4. Modülü yükle.
                module = importlib.util.module_from_spec(spec)
                if self.restricted_exec:
                    with open(file_path, encoding="utf-8", errors="ignore") as f:
                        source = f.read()
                    sandbox = self._validation_pipeline.sandbox if self._validation_pipeline else None
                    if sandbox:
                        restricted_module = sandbox.exec_module_restricted(
                            source, str(file_path)
                        )
                        if restricted_module is None:
                            print(
                                f"[bold red]✗ Kısıtlı çalıştırma hatası:[/bold red] '{file_path.name}'"
                            )
                            continue
                        module.__dict__.update(restricted_module.__dict__)
                    else:
                        spec.loader.exec_module(module)
                else:
                    spec.loader.exec_module(module)

                # 5. Bu dosyada tanımlı BasePlugin alt sınıflarını bul.
                plugin_classes = [
                    obj
                    for obj in module.__dict__.values()
                    if (
                        isinstance(obj, type)
                        and issubclass(obj, BasePlugin)
                        and obj is not BasePlugin
                        and getattr(obj, "__module__", None) == module.__name__
                    )
                ]
                multiple_plugins = len(plugin_classes) > 1

                for obj in plugin_classes:
                    instance_name = (
                        f"{plugin_name}.{obj.__name__}"
                        if multiple_plugins
                        else plugin_name
                    )

                    # Sınıftan örnek oluştur ve başlangıç kodunu çalıştır.
                    try:
                        plugin_instance = obj()
                        self.plugins[instance_name] = plugin_instance
                        plugin_instance.on_load()
                    except Exception:
                        # Hatalı başlatılan plugin kaydedilmemeli ve hook almamalı.
                        logger.exception(
                            f"Plugin başlatma hatası '{instance_name}'"
                        )
                        self.plugins.pop(instance_name, None)
                        continue

                    # Eğer plugin varsayılan olarak aktifse, hook'larını sisteme kaydet.
                    if plugin_instance.Enabled:
                        self._register_hooks(plugin_instance, sort_now=False)

                    # POST_PLUGIN_LOAD hook tetikle
                    self.trigger_hook(
                        HookType.POST_PLUGIN_LOAD,
                        plugin_name=instance_name,
                        plugin=plugin_instance,
                    )

                    logger.info(
                        f"Plugin yüklendi: {instance_name} v{plugin_instance.Version}"
                    )

            except SyntaxError:
                logger.exception(f"Plugin sözdizimi hatası '{file_path}'")
            except ImportError:
                logger.exception(f"Plugin import hatası '{file_path}'")
            except Exception:
                logger.exception(f"Plugin yüklenirken beklenmeyen hata '{file_path}'")

        # Tüm kayıtlar bittikten sonra hook listelerini bir kez sırala
        for hook_type in self.hooks:
            self.hooks[hook_type].sort(key=lambda x: x[0])

        logger.info(f"{len(self.plugins)} plugin yüklendi")

    def _register_hooks(self, plugin: BasePlugin, *, sort_now: bool = True) -> None:
        """
        Bir eklentinin dinlemek istediği olayları (hook'ları) sisteme kaydeder.

        Args:
            plugin: Kaydedilecek eklenti nesnesi.
            sort_now: False ise sıralamayı çağırana bırakır (toplu yükleme).
        """
        plugin_hooks = plugin.get_hooks()

        for hook_type, handler in plugin_hooks.items():
            self.hooks[hook_type].append((plugin.Priority, handler))
            if sort_now:
                self.hooks[hook_type].sort(key=lambda x: x[0])

    def _unregister_hooks(self, plugin: BasePlugin) -> None:
        """
        Bir eklentinin hook kayıtlarını sistemden siler.
        Plugin devre dışı bırakıldığında veya kaldırıldığında kullanılır.
        """
        plugin_hooks = plugin.get_hooks()
        for hook_type, handler in plugin_hooks.items():
            # İlgili hook listesinden, bu plugin'in handler'ını filtreleyerek yeni liste oluştur.
            self.hooks[hook_type] = [
                (p, h) for p, h in self.hooks[hook_type] if h != handler
            ]

    def unload_plugin(self, plugin_name: str) -> bool:
        """
        Belirtilen eklentiyi tamamen sistemden kaldırır.
        """
        plugin = self.plugins.get(plugin_name)
        if not plugin:
            logger.warning(f"Plugin bulunamadı: {plugin_name}")
            return False

        # Eklentinin temizlik kodunu (on_unload) çalıştır.
        try:
            plugin.on_unload()
        except Exception:
            logger.exception(f"Plugin on_unload hatası '{plugin_name}'")

        # Hook'ları sil.
        self._unregister_hooks(plugin)

        # Nesneyi sözlükten sil.
        del self.plugins[plugin_name]

        logger.info(f"Plugin kaldırıldı: {plugin_name}")
        return True

    def enable_plugin(self, plugin_name: str) -> bool:
        """
        Pasif durumdaki bir eklentiyi aktifleştirir. Hook'larını kaydeder.
        """
        plugin = self.plugins.get(plugin_name)
        if not plugin:
            logger.warning(f"Plugin bulunamadı: {plugin_name}")
            return False

        if plugin.Enabled:
            logger.info(f"Plugin zaten aktif: {plugin_name}")
            return True

        plugin.Enabled = True
        self._register_hooks(plugin)

        logger.info(f"Plugin etkinleştirildi: {plugin_name}")
        return True

    def disable_plugin(self, plugin_name: str) -> bool:
        """
        Aktif bir eklentiyi pasifleştirir. Hook'larını siler ama bellekte tutar.
        """
        plugin = self.plugins.get(plugin_name)
        if not plugin:
            logger.warning(f"Plugin bulunamadı: {plugin_name}")
            return False

        if not plugin.Enabled:
            logger.info(f"Plugin zaten devre dışı: {plugin_name}")
            return True

        plugin.Enabled = False
        self._unregister_hooks(plugin)

        logger.info(f"Plugin devre dışı bırakıldı: {plugin_name}")
        return True

    def trigger_hook(self, hook_type: HookType, **kwargs: Any) -> None:
        """
        BELİRLİ BİR OLAY GERÇEKLEŞTİĞİNDE ÇAĞRILIR.
        Kayıtlı tüm eklentilerin ilgili fonksiyonlarını sırayla çalıştırır.

        Args:
            hook_type: Tetiklenen olayın türü (örn: HookType.PRE_COMMAND).
            **kwargs: İşleyicilere (handler) gönderilecek parametreler (örn: command_line="help").
        """
        handlers = self.hooks.get(hook_type, [])

        for priority, handler in handlers:
            try:
                # İşleyici fonksiyonu çağır.
                handler(**kwargs)
            except Exception:
                # Bir eklentinin çökmesi, framework'ü veya diğer eklentileri durdurmamalı.
                logger.exception(f"Plugin hook hatası ({hook_type.value})")
                continue

    def get_all_plugins(self) -> dict[str, BasePlugin]:
        """Yüklü tüm plugin'leri döndürür."""
        return self.plugins

    def get_plugin(self, plugin_name: str) -> BasePlugin | None:
        """Belirtilen plugin'i döndürür."""
        return self.plugins.get(plugin_name)

    def get_enabled_plugins(self) -> dict[str, BasePlugin]:
        """Sadece aktif (enable edilmiş) plugin'leri filtreleyip döndürür."""
        return {name: plugin for name, plugin in self.plugins.items() if plugin.Enabled}
