import subprocess
import threading
import time
from datetime import datetime
from pathlib import Path

import psutil


# =========================================================
# CONFIGURAÇÃO
# =========================================================

# Leituras repetidas dentro deste intervalo reaproveitam a anterior
CACHE_SECONDS = 2.0

# Tempo máximo à espera do nvidia-smi
GPU_TIMEOUT_SECONDS = 2

GPU_FIELDS = "name,utilization.gpu,memory.used,memory.total,temperature.gpu"

GB = 1024 ** 3


def _pt(value, digits: int = 1) -> str:

    """Número em formato português: 5,1."""

    return f"{value:.{digits}f}".replace(".", ",")


def _number(text):

    """Texto -> número, ou None (o nvidia-smi escreve '[N/A]')."""

    try:
        return float(text)
    except ValueError:
        return None


def parse_gpu_line(line: str):

    """
    Lê uma linha do nvidia-smi:
        nome, utilização %, VRAM usada MiB, VRAM total MiB, temperatura
    Devolve None se a linha não for válida.
    """

    parts = [part.strip() for part in line.split(",")]

    if len(parts) < 5:
        return None

    # O nome pode ter vírgulas: os últimos quatro campos são numéricos
    name = ", ".join(parts[:-4])

    percent, used, total, temperature = (
        _number(part) for part in parts[-4:]
    )

    return {
        "name": name,
        "percent": None if percent is None else round(percent),
        "vram_used_gb": None if used is None else round(used / 1024, 1),
        "vram_total_gb": None if total is None else round(total / 1024, 1),
        "temperature": None if temperature is None else round(temperature),
    }


class SystemTools:

    _lock = threading.Lock()
    _cache = None
    _cache_time = 0.0
    _cpu_primed = False

    # =====================================================
    # HORA
    # =====================================================

    @staticmethod
    def get_time():

        return datetime.now().strftime("%H:%M")

    # =====================================================
    # ESTADO DO COMPUTADOR
    #
    # Devolve:
    #   cpu   {percent, threads}
    #   ram   {percent, used_gb, total_gb}
    #   disk  {mount, percent, free_gb, total_gb}  ou None
    #   gpu   {name, percent, vram_used_gb, vram_total_gb,
    #          temperature}                         ou None
    # =====================================================

    @classmethod
    def get_metrics(cls, max_age: float = CACHE_SECONDS) -> dict:

        with cls._lock:

            now = time.monotonic()

            if (
                cls._cache is not None
                and now - cls._cache_time < max_age
            ):
                return cls._cache

            metrics = cls._collect()

            cls._cache = metrics
            cls._cache_time = now

            return metrics

    @classmethod
    def _collect(cls) -> dict:

        # A primeira leitura do CPU precisa de um pequeno intervalo;
        # as seguintes comparam com a anterior e são instantâneas.
        if cls._cpu_primed:
            cpu = psutil.cpu_percent(interval=None)
        else:
            cpu = psutil.cpu_percent(interval=0.3)
            cls._cpu_primed = True

        memory = psutil.virtual_memory()

        return {
            "cpu": {
                "percent": round(cpu, 1),
                "threads": psutil.cpu_count(logical=True),
            },
            "ram": {
                "percent": round(memory.percent, 1),
                "used_gb": round(memory.used / GB, 1),
                "total_gb": round(memory.total / GB, 1),
            },
            "disk": cls._disk(),
            "gpu": cls._gpu(),
        }

    @staticmethod
    def _disk():

        mount = Path.home().anchor or "/"

        try:
            usage = psutil.disk_usage(mount)
        except OSError:
            return None

        return {
            "mount": mount,
            "percent": round(usage.percent, 1),
            "free_gb": round(usage.free / GB, 1),
            "total_gb": round(usage.total / GB, 1),
        }

    @staticmethod
    def _gpu():

        # Evita que apareça uma janela de consola no Windows
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)

        try:

            result = subprocess.run(
                [
                    "nvidia-smi",
                    f"--query-gpu={GPU_FIELDS}",
                    "--format=csv,noheader,nounits",
                ],
                capture_output=True,
                text=True,
                timeout=GPU_TIMEOUT_SECONDS,
                creationflags=flags,
            )

        except (OSError, subprocess.SubprocessError):
            return None

        if result.returncode != 0:
            return None

        lines = result.stdout.strip().splitlines()

        if not lines:
            return None

        # Só a primeira placa NVIDIA
        return parse_gpu_line(lines[0])

    # =====================================================
    # TEXTO PARA O ASSISTENTE
    # =====================================================

    @classmethod
    def describe(cls, metrics: dict) -> str:

        cpu = metrics["cpu"]
        ram = metrics["ram"]
        disk = metrics.get("disk")
        gpu = metrics.get("gpu")

        lines = [
            f"CPU: {cpu['percent']:.0f}% de utilização "
            f"({cpu['threads']} threads).",
            f"RAM: {_pt(ram['used_gb'])} GB usados de "
            f"{_pt(ram['total_gb'])} GB ({ram['percent']:.0f}%).",
        ]

        if disk:

            lines.append(
                f"Disco {disk['mount']}: {_pt(disk['free_gb'])} GB livres "
                f"de {_pt(disk['total_gb'])} GB "
                f"({disk['percent']:.0f}% usado)."
            )

        if gpu:

            parts = [gpu["name"]]

            if gpu["percent"] is not None:
                parts.append(f"{gpu['percent']}% de utilização")

            if (
                gpu["vram_used_gb"] is not None
                and gpu["vram_total_gb"] is not None
            ):
                parts.append(
                    f"VRAM {_pt(gpu['vram_used_gb'])} de "
                    f"{_pt(gpu['vram_total_gb'])} GB"
                )

            if gpu["temperature"] is not None:
                parts.append(f"{gpu['temperature']} °C")

            lines.append("GPU: " + ", ".join(parts) + ".")

        else:

            lines.append(
                "GPU: não consegui ler os dados da placa gráfica NVIDIA "
                "(nvidia-smi indisponível)."
            )

        lines.append("Temperatura do CPU: indisponível neste sistema.")

        return "\n".join(lines)