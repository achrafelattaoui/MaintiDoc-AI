"""LLM client protocol, Ollama HTTP client implementation, and deterministic test double."""

from __future__ import annotations

import base64
import io
import threading
import time
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

import httpx
import psutil
from pydantic import BaseModel, Field

from app.core.config import get_settings

_PHYSICAL_CORES = psutil.cpu_count(logical=False) or 4
_GPU_SEMAPHORE = threading.BoundedSemaphore(max(1, get_settings().GPU_MAX_CONCURRENT_CALLS))


class LLMResponse(BaseModel):
    """Encapsulates raw text output and execution metadata from LLM invocation."""

    content: str
    model_name: str
    model_version: str
    supports_vision: bool = False
    vision_applied: bool = False
    warning: str | None = None
    latency_seconds: float = Field(default=0.0, ge=0.0)


@runtime_checkable
class LLMClient(Protocol):
    """Protocol for LLM interactions (generation and multimodal vision)."""

    @property
    def model_name(self) -> str:
        """Name of the configured model."""
        ...

    @property
    def model_version(self) -> str:
        """Model tag, revision, or version string."""
        ...

    @property
    def supports_vision(self) -> bool:
        """Whether the model can process image inputs according to capability checks."""
        ...

    def generate(
        self,
        prompt: str,
        system_prompt: str | None = None,
        images: list[str | bytes | Path] | None = None,
        timeout_seconds: float | None = None,
    ) -> LLMResponse:
        """Execute text or vision inference with a hard timeout per call."""
        ...


class OllamaClient:
    """Production Ollama client communicating via HTTP REST endpoints.

    Strictly forbids silent fallback to mock. If Ollama is unreachable or model
    is not installed, raises explicit RuntimeError.
    """

    def __init__(
        self,
        base_url: str | None = None,
        model_name: str | None = None,
        timeout_seconds: float | None = None,
    ) -> None:
        settings = get_settings()
        self.base_url = (base_url or settings.OLLAMA_BASE_URL).rstrip("/")
        self._model_name = model_name or settings.OLLAMA_MODEL
        self.default_timeout = timeout_seconds or settings.OLLAMA_TIMEOUT_SECONDS
        self._model_version = "unknown"
        self._supports_vision = False
        self._inspect_model()

    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def model_version(self) -> str:
        return self._model_version

    @property
    def supports_vision(self) -> bool:
        return self._supports_vision

    def _inspect_model(self) -> None:
        """Inspect model presence and vision capabilities via Ollama /api/show."""
        url = f"{self.base_url}/api/show"
        try:
            with httpx.Client(timeout=5.0) as client:
                resp = client.post(url, json={"name": self._model_name})
                if resp.status_code == 404:
                    raise RuntimeError(
                        f"Ollama model '{self._model_name}' is not installed at {self.base_url}. "
                        f"Install with: ollama pull {self._model_name}. "
                        "Silent fallback to mock is strictly forbidden outside tests."
                    )
                resp.raise_for_status()
                data = resp.json()

                details = data.get("details", {})
                families = details.get("families", [])
                family = details.get("family", "")
                self._model_version = details.get("parameter_size", "standard")

                # Detect multimodal vision capabilities
                vision_markers = {
                    "clip",
                    "vision",
                    "mllama",
                    "llava",
                    "qwen2-vl",
                    "qwen25vl",
                    "qwen2.5-vl",
                    "minicpm-v",
                }
                detected = any(m in family.lower() for m in vision_markers) or any(
                    any(m in str(f).lower() for m in vision_markers) for f in families
                )
                self._supports_vision = bool(detected)
        except httpx.ConnectError as exc:
            raise RuntimeError(
                f"Cannot connect to Ollama server at {self.base_url}: {exc}. "
                "Ensure Ollama is running ('ollama serve'). "
                "Silent fallback to mock is strictly forbidden outside tests."
            ) from exc
        except Exception as exc:
            if isinstance(exc, RuntimeError):
                raise
            raise RuntimeError(
                f"Failed to inspect Ollama model '{self._model_name}': {exc}"
            ) from exc

    def _encode_image(self, image: str | bytes | Path, max_dim: int | None = None) -> str:
        """Convert image to base64 string for Ollama API, optimizing for fast inference."""
        from PIL import Image

        if max_dim is None:
            max_dim = get_settings().MAX_IMAGE_DIM

        if isinstance(image, Path) or (isinstance(image, str) and Path(image).is_file()):
            img = Image.open(image).convert("RGB")
        elif isinstance(image, (bytes, io.BytesIO)):
            raw_bytes = image.getvalue() if isinstance(image, io.BytesIO) else image
            img = Image.open(io.BytesIO(raw_bytes)).convert("RGB")
        elif isinstance(image, str):
            return image
        else:
            raise ValueError(f"Unsupported image type: {type(image)}")

        # Downscale if larger than max_dim to maintain fast CPU inference (<30s)
        if max(img.size) > max_dim:
            img.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)

        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=85)
        return base64.b64encode(buf.getvalue()).decode("utf-8")

    def warmup(self) -> None:
        """Preload model into memory with keep_alive to eliminate cold-start latency."""
        url = f"{self.base_url}/api/generate"
        try:
            with httpx.Client(timeout=45.0) as client:
                client.post(
                    url,
                    json={
                        "model": self._model_name,
                        "prompt": "",
                        "keep_alive": "60m",
                    },
                )
        except Exception:
            pass

    def generate(
        self,
        prompt: str,
        system_prompt: str | None = None,
        images: list[str | bytes | Path] | None = None,
        timeout_seconds: float | None = None,
    ) -> LLMResponse:
        """Execute text or vision inference with a hard timeout per call."""
        timeout = timeout_seconds or min(self.default_timeout, get_settings().AGENT_TOTAL_TIMEOUT_SECONDS)
        url = f"{self.base_url}/api/generate"

        payload: dict[str, Any] = {
            "model": self._model_name,
            "prompt": prompt,
            "stream": False,
            "format": "json",
            "keep_alive": "60m",
            "options": {
                "temperature": 0.1,
                "num_predict": 180,
                "num_ctx": 4096 if images else 2048,
                "num_thread": _PHYSICAL_CORES,
            },
        }
        if system_prompt:
            payload["system"] = system_prompt

        warning: str | None = None
        vision_applied = False

        if images:
            if not self._supports_vision:
                warning = (
                    f"Model '{self._model_name}' lacks vision capability "
                    "according to 'ollama show'. "
                    "Image input was ignored and request was processed in text-only mode."
                )
            else:
                encoded = [self._encode_image(img) for img in images]
                payload["images"] = encoded
                vision_applied = True

        start_t = time.perf_counter()
        try:
            with _GPU_SEMAPHORE:
                with httpx.Client(timeout=timeout) as client:
                    resp = client.post(url, json=payload)
                    resp.raise_for_status()
                    data = resp.json()
                    content = str(data.get("response", "")).strip()
        except httpx.TimeoutException as exc:
            raise TimeoutError(
                f"Ollama call timed out after {timeout:.1f}s for model '{self._model_name}'"
            ) from exc
        except Exception as exc:
            raise RuntimeError(
                f"Ollama generation failed for model '{self._model_name}': {exc}"
            ) from exc

        elapsed = time.perf_counter() - start_t
        return LLMResponse(
            content=content,
            model_name=self._model_name,
            model_version=self._model_version,
            supports_vision=self._supports_vision,
            vision_applied=vision_applied,
            warning=warning,
            latency_seconds=round(elapsed, 3),
        )


class FakeLLM:
    """Deterministic test double for fast, reproducible offline tests without GPU/Ollama."""

    def __init__(
        self,
        model_name: str = "FakeLLM-Test",
        model_version: str = "mock-1.0",
        supports_vision: bool = True,
        responses: list[str] | None = None,
        canned_response: str | None = None,
        simulate_timeout: bool = False,
        simulate_error: Exception | None = None,
    ) -> None:
        self._model_name = model_name
        self._model_version = model_version
        self._supports_vision = supports_vision
        self._responses = list(responses) if responses else []
        self._canned_response = canned_response
        self._simulate_timeout = simulate_timeout
        self._simulate_error = simulate_error
        self.call_count = 0
        self.calls: list[dict[str, Any]] = []

    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def model_version(self) -> str:
        return self._model_version

    @property
    def supports_vision(self) -> bool:
        return self._supports_vision

    def generate(
        self,
        prompt: str,
        system_prompt: str | None = None,
        images: list[str | bytes | Path] | None = None,
        timeout_seconds: float | None = None,
    ) -> LLMResponse:
        self.call_count += 1
        self.calls.append(
            {
                "prompt": prompt,
                "system_prompt": system_prompt,
                "has_images": bool(images),
                "timeout_seconds": timeout_seconds,
            }
        )

        if self._simulate_timeout:
            raise TimeoutError("Simulated LLM call timeout")

        if self._simulate_error:
            raise self._simulate_error

        warning: str | None = None
        vision_applied = False
        if images:
            if not self._supports_vision:
                warning = (
                    f"Model '{self._model_name}' lacks vision capability. "
                    "Image was ignored; answered with text alone."
                )
            else:
                vision_applied = True

        if self._responses:
            content = self._responses.pop(0)
        elif self._canned_response is not None:
            content = self._canned_response
        else:
            # Default deterministic behavior: return JSON with valid evidence ID if in prompt
            content = (
                '{"answer": "Information validée basée sur la documentation technique.", '
                '"evidence_ids": ["E1"], '
                '"uncertainties": []}'
            )

        return LLMResponse(
            content=content,
            model_name=self._model_name,
            model_version=self._model_version,
            supports_vision=self._supports_vision,
            vision_applied=vision_applied,
            warning=warning,
            latency_seconds=0.01,
        )
