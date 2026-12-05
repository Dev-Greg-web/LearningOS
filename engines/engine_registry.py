"""
Cel pliku:
    Automatyczny rejestr wtyczek (`EngineRegistry`) skanujący katalogi
    `engines/visual/` oraz `engines/audio/`, aby rejestrować nowe silniki bez
    jakichkolwiek zmian w `main.py` czy kodzie frontendu.

Format danych wejściowych:
    - Ścieżki pakietów Pythona (`engines.visual`, `engines.audio`) oraz słownik
      konfiguracji `config.json` przy tworzeniu instancji silnika.

Format danych wyjściowych:
    - Listy metadanych zarejestrowanych silników (`list[dict]`) oraz gotowe
      instancje `BaseVisualEngine` / `BaseAudioEngine`.

Klucze używane z `config.json`:
    - Przekazuje cały obiekt `config` do instancjonowanych silników.
"""

from __future__ import annotations

import importlib
import inspect
import pkgutil
from typing import Any

from engines.base import BaseAudioEngine, BaseVisualEngine


class EngineRegistry:
    """Rejestr silników wizualnych i audio z automatycznym wykrywaniem modułów."""

    def __init__(self) -> None:
        self._visual_engines: dict[str, type[BaseVisualEngine]] = {}
        self._audio_engines: dict[str, type[BaseAudioEngine]] = {}

    def discover(self) -> "EngineRegistry":
        """Skanuje `engines.visual` i `engines.audio` i rejestruje klasy silników."""
        self._visual_engines.clear()
        self._audio_engines.clear()

        self._scan_package("engines.visual", BaseVisualEngine, self._visual_engines)
        self._scan_package("engines.audio", BaseAudioEngine, self._audio_engines)
        return self

    def _scan_package(
        self,
        package_name: str,
        base_class: type,
        target_map: dict[str, type],
    ) -> None:
        package = importlib.import_module(package_name)
        package_paths = getattr(package, "__path__", None)
        if not package_paths:
            return

        for module_info in pkgutil.iter_modules(package_paths):
            if module_info.name.startswith("_"):
                continue
            full_name = f"{package_name}.{module_info.name}"
            module = importlib.import_module(full_name)
            for _, obj in inspect.getmembers(module, inspect.isclass):
                if obj is base_class or not issubclass(obj, base_class):
                    continue
                if inspect.isabstract(obj):
                    continue
                engine_id = getattr(obj, "engine_id", "").strip()
                if not engine_id:
                    continue
                target_map[engine_id] = obj

    def list_visual_engines(self) -> list[dict[str, Any]]:
        """Zwraca posortowaną listę metadanych silników wizualnych."""
        preferred_order = {"tailwind": 0, "notebooklm": 1, "comfyui_flux": 2}
        ordered = sorted(
            self._visual_engines.values(),
            key=lambda cls: (preferred_order.get(cls.engine_id, 99), cls.engine_id),
        )
        return [cls.get_metadata() for cls in ordered]

    def list_audio_engines(self) -> list[dict[str, Any]]:
        """Zwraca listę metadanych silników audio."""
        ordered = sorted(self._audio_engines.values(), key=lambda cls: cls.engine_id)
        return [cls.get_metadata() for cls in ordered]

    def get_visual_engine(self, engine_id: str, config: dict[str, Any]) -> BaseVisualEngine:
        """Tworzy instancję silnika wizualnego po jego `engine_id` (obsługuje alias `comfyui`)."""
        normalized = "comfyui_flux" if engine_id == "comfyui" else engine_id
        cls = self._visual_engines.get(normalized)
        if cls is None:
            available = ", ".join(sorted(self._visual_engines))
            raise ValueError(f"Nieznany silnik wizualny '{engine_id}'. Dostępne: {available}")
        return cls(config)

    def get_audio_engine(self, engine_id: str, config: dict[str, Any]) -> BaseAudioEngine:
        """Tworzy instancję silnika audio po jego `engine_id`."""
        cls = self._audio_engines.get(engine_id)
        if cls is None:
            available = ", ".join(sorted(self._audio_engines))
            raise ValueError(f"Nieznany silnik audio '{engine_id}'. Dostępne: {available}")
        return cls(config)
