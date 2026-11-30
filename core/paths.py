# core/paths.py
# Yol güvenliği yardımcıları.
#
# Kullanıcı girdisinden gelen depo adlarını ve göreli yolları doğrular;
# hedefin taban dizin dışına çıkmasını (path traversal) engeller.

from __future__ import annotations

import re
from pathlib import Path

# Depo adları: küçük harf, rakam, nokta, tire ve alt çizgi; en fazla 64 karakter.
SAFE_NAME_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_.-]{0,63}$")


def is_safe_name(name: str) -> bool:
    """
    Bir adın dosya sistemi bileşeni olarak güvenli olup olmadığını söyler.

    Args:
        name (str): Doğrulanacak ad (depo adı vb.).

    Returns:
        bool: Ad güvenli ise True.
    """
    return bool(SAFE_NAME_PATTERN.fullmatch(name))


def safe_join(base: Path | str, *parts: str) -> Path:
    """
    Parçaları taban dizine ekler ve sonucun taban dizin içinde kaldığını doğrular.

    Args:
        base (Path | str): İzin verilen taban dizin.
        *parts (str): Taban dizine eklenecek göreli parçalar.

    Returns:
        Path: Taban dizin içinde çözümlenmiş mutlak yol.

    Raises:
        ValueError: Sonuç taban dizinin dışına çıkıyorsa.
    """
    base_path = Path(base).resolve()
    candidate = base_path.joinpath(*parts).resolve()
    try:
        candidate.relative_to(base_path)
    except ValueError:
        raise ValueError(
            f"Yol taban dizinin dışına çıkıyor: {candidate}"
        ) from None
    return candidate
