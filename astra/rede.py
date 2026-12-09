"""Rede local: descobre o endereço do PC na rede de casa e gera o QR code para conectar aparelhos."""
from __future__ import annotations

import io
import socket
from urllib.parse import quote


def ips_locais() -> list[str]:
    """Endereços IPv4 deste PC na rede local (ex.: 192.168.0.10), o principal primeiro."""
    ips: list[str] = []
    try:
        # Não envia nada: só pergunta ao sistema qual interface usaria para sair.
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))
            ips.append(s.getsockname()[0])
    except OSError:
        pass
    try:
        for ip in socket.gethostbyname_ex(socket.gethostname())[2]:
            if ip not in ips:
                ips.append(ip)
    except OSError:
        pass
    return [ip for ip in ips if not ip.startswith(("127.", "169.254.", "0."))]


def endereco_rede(porta: int, senha: str = "", caminho: str = "/") -> str | None:
    ips = ips_locais()
    if not ips:
        return None
    url = f"http://{ips[0]}:{porta}{caminho}"
    return f"{url}#senha={quote(senha)}" if senha else url


def qr_svg(texto: str) -> str:
    """QR code em SVG (sem internet)."""
    import qrcode
    import qrcode.image.svg

    img = qrcode.make(texto, image_factory=qrcode.image.svg.SvgPathImage, box_size=10, border=2)
    buf = io.BytesIO()
    img.save(buf)
    return buf.getvalue().decode("utf-8")
