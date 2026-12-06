from __future__ import annotations

import json
import logging
import subprocess
from typing import Any

import httpx

from app.core.config import settings

logger = logging.getLogger("lanocr.gpu")

DOCKER_SOCKET = "/var/run/docker.sock"
VLLM_CONTAINER = "lanocr-paddleocr-vl-18"
LLM_CONTAINER = "lanocr-llm"
BACKEND_CONTAINER = "lanocr-backend"


def _docker_client(timeout: float = 10.0) -> httpx.Client:
    transport = httpx.HTTPTransport(uds=DOCKER_SOCKET)
    return httpx.Client(transport=transport, base_url="http://docker", timeout=timeout)


def _parse_compute_apps(text: str) -> list[dict[str, Any]]:
    apps: list[dict[str, Any]] = []
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line:
            continue
        parts = [p.strip() for p in line.split(",")]
        if len(parts) < 3:
            continue
        pid_s, pname, mem_s = parts[0], ",".join(parts[1:-1]), parts[-1]
        mem_mb = 0
        for tok in mem_s.replace("MiB", "").split():
            if tok.isdigit():
                mem_mb = int(tok)
                break
        try:
            pid = int(pid_s)
        except ValueError:
            pid = 0
        apps.append({"pid": pid, "process_name": pname, "memory_mb": mem_mb})
    return apps


def _local_nvidia_compute_apps() -> list[dict[str, Any]]:
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-compute-apps=pid,process_name,used_memory", "--format=csv,noheader"],
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=5,
        )
        return _parse_compute_apps(out)
    except Exception:
        return []


def _local_gpu_overview() -> dict[str, Any]:
    try:
        out = subprocess.check_output(
            [
                "nvidia-smi",
                "--query-gpu=name,memory.used,memory.total,memory.free,utilization.gpu",
                "--format=csv,noheader,nounits",
            ],
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=5,
        ).strip()
        if not out:
            return {}
        line = out.splitlines()[0]
        parts = [p.strip() for p in line.split(",")]
        return {
            "gpu_name": parts[0],
            "gpu_used_mb": int(float(parts[1])),
            "gpu_total_mb": int(float(parts[2])),
            "gpu_free_mb": int(float(parts[3])),
            "gpu_util_pct": int(float(parts[4])),
        }
    except Exception:
        return {}


def get_gpu_free_mb() -> int:
    """Return free GPU VRAM in MiB (or 0 if unavailable)."""
    return int(_local_gpu_overview().get("gpu_free_mb") or 0)


def _docker_container_inspect(name: str) -> dict[str, Any] | None:
    try:
        with _docker_client(timeout=5.0) as client:
            r = client.get(f"/containers/{name}/json")
            if r.status_code == 200:
                return r.json()
    except Exception as exc:
        logger.debug("Docker inspect failed for %s: %s", name, exc)
    return None


def _docker_container_exec(name: str, cmd: list[str], timeout: float = 8.0) -> str:
    try:
        with _docker_client(timeout=timeout) as client:
            r = client.post(
                f"/containers/{name}/exec",
                json={"AttachStdout": True, "AttachStderr": False, "Cmd": cmd},
            )
            if r.status_code != 201:
                return ""
            exec_id = r.json().get("Id", "")
            if not exec_id:
                return ""
            sr = client.post(f"/exec/{exec_id}/start", json={"Detach": False, "Tty": False})
            if sr.status_code != 200:
                return ""
            # Strip Docker 8-byte multiplexed stream headers if present
            raw = sr.content
            out_chunks: list[bytes] = []
            idx = 0
            while idx + 8 <= len(raw) and raw[idx] in (1, 2) and raw[idx + 1 : idx + 4] == b"\x00\x00\x00":
                frame_len = int.from_bytes(raw[idx + 4 : idx + 8], "big")
                idx += 8
                out_chunks.append(raw[idx : idx + frame_len])
                idx += frame_len
            if out_chunks:
                return b"".join(out_chunks).decode("utf-8", errors="ignore")
            return sr.text
    except Exception as exc:
        logger.debug("Docker exec failed in %s: %s", name, exc)
    return ""


def is_vllm_container_running() -> bool:
    info = _docker_container_inspect(VLLM_CONTAINER)
    if not info:
        return False
    return bool(info.get("State", {}).get("Running", False))


def stop_vllm_container(timeout_sec: int = 8) -> bool:
    """Stop lanocr-paddleocr-vl-18 via Docker socket so all ~6GB vLLM GPU VRAM is freed safely."""
    info = _docker_container_inspect(VLLM_CONTAINER)
    if not info or not info.get("State", {}).get("Running"):
        return False
    try:
        with _docker_client(timeout=max(15.0, float(timeout_sec + 8))) as client:
            r = client.post(f"/containers/{VLLM_CONTAINER}/stop", params={"t": timeout_sec})
            return r.status_code in (204, 304)
    except Exception as exc:
        logger.warning("Failed to stop %s: %s", VLLM_CONTAINER, exc)
        return False


def start_vllm_container() -> bool:
    """Start lanocr-paddleocr-vl-18 via Docker socket when an OCR job arrives or wake is requested."""
    info = _docker_container_inspect(VLLM_CONTAINER)
    if info and info.get("State", {}).get("Running"):
        return True
    try:
        with _docker_client(timeout=20.0) as client:
            r = client.post(f"/containers/{VLLM_CONTAINER}/start")
            return r.status_code in (204, 304)
    except Exception as exc:
        logger.warning("Failed to start %s: %s", VLLM_CONTAINER, exc)
        return False


def _ollama_loaded_models() -> list[dict[str, Any]]:
    base = settings.llm_base_url.rstrip("/")
    root = base[:-3] if base.endswith("/v1") else base
    try:
        with httpx.Client(timeout=3.0) as client:
            r = client.get(f"{root}/api/ps")
            if r.status_code == 200:
                return r.json().get("models", [])
    except Exception:
        pass
    return []


def collect_project_vram_status(layout_worker_pids: list[int] | None = None) -> dict[str, Any]:
    """Collect real-time GPU card totals and per-container VRAM process breakdown for lanOCR."""
    overview = _local_gpu_overview()
    processes: list[dict[str, Any]] = []

    # 1) vLLM OCR Engine container
    vllm_info = _docker_container_inspect(VLLM_CONTAINER)
    vllm_running = bool(vllm_info and vllm_info.get("State", {}).get("Running"))
    if vllm_running:
        raw = _docker_container_exec(
            VLLM_CONTAINER,
            ["nvidia-smi", "--query-compute-apps=pid,process_name,used_memory", "--format=csv,noheader"],
        )
        v_apps = _parse_compute_apps(raw)
        if v_apps:
            for app in v_apps:
                processes.append(
                    {
                        "scope": "vllm",
                        "component": "OCR 视觉识别引擎 (vLLM)",
                        "container": VLLM_CONTAINER,
                        "model": settings.vl_rec_api_model_name,
                        "pid": app["pid"],
                        "process_name": app["process_name"],
                        "memory_mb": app["memory_mb"],
                        "status": "running",
                        "releasable": True,
                    }
                )
        else:
            processes.append(
                {
                    "scope": "vllm",
                    "component": "OCR 视觉识别引擎 (vLLM)",
                    "container": VLLM_CONTAINER,
                    "model": settings.vl_rec_api_model_name,
                    "pid": 0,
                    "process_name": "VLLM::EngineCore",
                    "memory_mb": 0,
                    "status": "running",
                    "releasable": True,
                }
            )
    else:
        processes.append(
            {
                "scope": "vllm",
                "component": "OCR 视觉识别引擎 (vLLM)",
                "container": VLLM_CONTAINER,
                "model": settings.vl_rec_api_model_name,
                "pid": 0,
                "process_name": "已休眠停止",
                "memory_mb": 0,
                "status": "stopped",
                "releasable": False,
            }
        )

    # 2) PaddleOCR PP-DocLayoutV4 layout workers inside lanocr-backend
    backend_apps = _local_nvidia_compute_apps()
    if backend_apps:
        for app in backend_apps:
            processes.append(
                {
                    "scope": "layout",
                    "component": "版面分析模块 (PP-DocLayoutV4)",
                    "container": BACKEND_CONTAINER,
                    "model": "PP-DocLayoutV4",
                    "pid": app["pid"],
                    "process_name": app["process_name"],
                    "memory_mb": app["memory_mb"],
                    "status": "running",
                    "releasable": True,
                }
            )
    else:
        processes.append(
            {
                "scope": "layout",
                "component": "版面分析模块 (PP-DocLayoutV4)",
                "container": BACKEND_CONTAINER,
                "model": "PP-DocLayoutV4",
                "pid": (layout_worker_pids[0] if layout_worker_pids else 0),
                "process_name": "运行中" if layout_worker_pids else "已释放",
                "memory_mb": 0,
                "status": "running" if layout_worker_pids else "stopped",
                "releasable": bool(layout_worker_pids),
            }
        )

    # 3) Local Ollama container (lanocr-llm)
    llm_info = _docker_container_inspect(LLM_CONTAINER)
    llm_running = bool(llm_info and llm_info.get("State", {}).get("Running"))
    loaded_models = _ollama_loaded_models() if llm_running else []
    model_names = ", ".join(m.get("name", "") for m in loaded_models if m.get("name")) or "未加载模型（空闲）"
    if llm_running:
        raw_llm = _docker_container_exec(
            LLM_CONTAINER,
            ["nvidia-smi", "--query-compute-apps=pid,process_name,used_memory", "--format=csv,noheader"],
        )
        l_apps = _parse_compute_apps(raw_llm)
        if l_apps:
            for app in l_apps:
                processes.append(
                    {
                        "scope": "ollama",
                        "component": "本地翻译/总结大模型 (Ollama)",
                        "container": LLM_CONTAINER,
                        "model": model_names,
                        "pid": app["pid"],
                        "process_name": app["process_name"],
                        "memory_mb": app["memory_mb"],
                        "status": "running",
                        "releasable": True,
                    }
                )
        else:
            est_vram = sum(int((m.get("size_vram") or 0) // (1024 * 1024)) for m in loaded_models)
            processes.append(
                {
                    "scope": "ollama",
                    "component": "本地翻译/总结大模型 (Ollama)",
                    "container": LLM_CONTAINER,
                    "model": model_names,
                    "pid": 0,
                    "process_name": "llama-server" if loaded_models else "空闲待命",
                    "memory_mb": est_vram,
                    "status": "running" if loaded_models else "idle",
                    "releasable": bool(loaded_models),
                }
            )
    else:
        processes.append(
            {
                "scope": "ollama",
                "component": "本地翻译/总结大模型 (Ollama)",
                "container": LLM_CONTAINER,
                "model": "容器未运行",
                "pid": 0,
                "process_name": "已停止",
                "memory_mb": 0,
                "status": "stopped",
                "releasable": False,
            }
        )

    project_used_mb = sum(int(p.get("memory_mb") or 0) for p in processes)
    return {
        **overview,
        "project_used_mb": project_used_mb,
        "vllm_running": vllm_running,
        "processes": processes,
    }
