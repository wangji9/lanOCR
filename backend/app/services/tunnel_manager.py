from __future__ import annotations

import logging
import re
import threading
import time
from typing import Any

import httpx

from app.core.config import settings
from app.core.database import db
from app.services.gpu_monitor import _docker_client, _docker_container_inspect

logger = logging.getLogger("lanocr.tunnel")

TUNNEL_CONTAINER = "lanocr-tunnel"
TUNNEL_IMAGE = "cloudflare/cloudflared:latest"
_QUICK_URL_RE = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com", re.IGNORECASE)
_tunnel_lock = threading.Lock()


def _get_effective_token() -> str:
    return (db.get_setting("cf_tunnel_token", "") or settings.cf_tunnel_token or "").strip()


def _fetch_quick_tunnel_url(container_running: bool) -> str:
    if not container_running:
        return ""
    try:
        with httpx.Client(timeout=2.0) as client:
            r = client.get(f"http://{TUNNEL_CONTAINER}:2000/quicktunnel")
            if r.status_code == 200:
                host = (r.json().get("hostname") or "").strip()
                if host:
                    return host if host.startswith("https://") else f"https://{host}"
    except Exception:
        pass
    try:
        with _docker_client(timeout=4.0) as client:
            lr = client.get(f"/containers/{TUNNEL_CONTAINER}/logs", params={"stdout": 1, "stderr": 1, "tail": 100})
            if lr.status_code == 200:
                txt = lr.content.decode("utf-8", errors="ignore")
                matches = _QUICK_URL_RE.findall(txt)
                if matches:
                    return matches[-1]
    except Exception:
        pass
    return ""


def get_tunnel_status() -> dict[str, Any]:
    info = _docker_container_inspect(TUNNEL_CONTAINER)
    running = bool(info and info.get("State", {}).get("Running"))
    cmd_args = (info or {}).get("Config", {}).get("Cmd") or []
    is_named = "run" in cmd_args and "--token" in cmd_args
    custom_domain = (db.get_setting("tunnel_custom_domain", "") or "humtextai.xyz").strip()
    saved_tok = _get_effective_token()
    quick_url = "" if is_named else _fetch_quick_tunnel_url(running)
    if is_named:
        public_url = f"https://{custom_domain}" if custom_domain else ""
    else:
        public_url = quick_url
    return {
        "running": running,
        "mode": "named" if is_named else "quick",
        "has_token": bool(saved_tok),
        "custom_domain": custom_domain,
        "quick_url": quick_url,
        "public_url": public_url,
    }


def _build_tunnel_cmd(cf_token: str) -> list[str]:
    if cf_token:
        return [
            "tunnel",
            "--no-autoupdate",
            "--protocol",
            "http2",
            "--metrics",
            "0.0.0.0:2000",
            "run",
            "--token",
            cf_token,
        ]
    return [
        "tunnel",
        "--no-autoupdate",
        "--protocol",
        "http2",
        "--metrics",
        "0.0.0.0:2000",
        "--url",
        "http://lanocr-frontend:80",
    ]


def _extract_tunnel_token(raw: str) -> str:
    txt = (raw or "").strip()
    if not txt:
        return ""
    m = re.search(r"(eyJ[A-Za-z0-9_=-]{30,})", txt)
    if m:
        return m.group(1)
    return txt


def reconfigure_tunnel(cf_token: str | None = None, custom_domain: str | None = None) -> dict[str, Any]:
    with _tunnel_lock:
        if custom_domain is not None:
            cleaned_dom = custom_domain.strip().removeprefix("https://").removeprefix("http://").strip("/")
            db.set_setting("tunnel_custom_domain", cleaned_dom or "humtextai.xyz")
        if cf_token is not None:
            db.set_setting("cf_tunnel_token", _extract_tunnel_token(cf_token))

        effective_tok = _get_effective_token()
        desired_cmd = _build_tunnel_cmd(effective_tok)

        info = _docker_container_inspect(TUNNEL_CONTAINER)
        if not info:
            backend_info = _docker_container_inspect("lanocr-backend")
            nets = list(((backend_info or {}).get("NetworkSettings", {}).get("Networks") or {}).keys())
            network_name = nets[0] if nets else "bridge"
        else:
            nets = list((info.get("NetworkSettings", {}).get("Networks") or {}).keys())
            network_name = nets[0] if nets else "bridge"

        try:
            with _docker_client(timeout=25.0) as client:
                if info:
                    client.post(f"/containers/{TUNNEL_CONTAINER}/stop", params={"t": 3})
                    client.delete(f"/containers/{TUNNEL_CONTAINER}", params={"force": 1})

                create_body = {
                    "Image": TUNNEL_IMAGE,
                    "Cmd": desired_cmd,
                    "HostConfig": {
                        "RestartPolicy": {"Name": "unless-stopped"},
                        "NetworkMode": network_name,
                    },
                }
                cr = client.post(
                    f"/containers/create",
                    params={"name": TUNNEL_CONTAINER},
                    json=create_body,
                )
                if cr.status_code not in (200, 201):
                    raise RuntimeError(f"创建隧道容器失败: {cr.text[:240]}")
                sr = client.post(f"/containers/{TUNNEL_CONTAINER}/start")
                if sr.status_code not in (204, 304):
                    raise RuntimeError(f"启动隧道容器失败: {sr.text[:240]}")
        except Exception as exc:
            logger.warning("Tunnel reconfigure error: %s", exc)
            raise

        # Give cloudflared a moment to establish edge connection
        time.sleep(2.5)
        return get_tunnel_status()


def reconcile_on_boot() -> None:
    """Ensure lanocr-tunnel runs with any persisted Named Tunnel token after compose up."""
    try:
        tok = _get_effective_token()
        if not tok:
            return
        info = _docker_container_inspect(TUNNEL_CONTAINER)
        cmd_args = (info or {}).get("Config", {}).get("Cmd") or []
        if tok not in cmd_args:
            logger.info("Reconciling lanocr-tunnel with saved Cloudflare Tunnel token...")
            reconfigure_tunnel(cf_token=tok)
    except Exception as exc:
        logger.debug("Tunnel boot reconcile skipped: %s", exc)
