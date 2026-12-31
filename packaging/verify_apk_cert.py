"""Проверка подписи APK: сертификат должен совпадать с постоянным ключом релиза."""

from __future__ import annotations

import hashlib
import struct
import sys

EXPECTED_CERT_SHA256 = "2111b899740be21625ac9ef5a70b191f6009e28c7d0c48c18134789e88526a00"

APK_SIG_BLOCK_MAGIC = b"APK Sig Block 42"
APK_SIGNATURE_SCHEME_V2_BLOCK_ID = 0x7109871A
APK_SIGNATURE_SCHEME_V3_BLOCK_ID = 0xF05368C0


def _lp(data: bytes, pos: int) -> tuple[bytes, int]:
    """Читает поле с uint32-длиной в начале."""
    if pos + 4 > len(data):
        raise ValueError("повреждён блок подписи APK")
    length = struct.unpack_from("<I", data, pos)[0]
    start = pos + 4
    end = start + length
    if end > len(data):
        raise ValueError("повреждён блок подписи APK")
    return data[start:end], end


def _certs_from_scheme_block(value: bytes) -> list[bytes]:
    signers, _ = _lp(value, 0)
    certs: list[bytes] = []
    pos = 0
    while pos < len(signers):
        signer, pos = _lp(signers, pos)
        signed_data, _ = _lp(signer, 0)
        _, pos2 = _lp(signed_data, 0)  # digests
        cert_seq, _ = _lp(signed_data, pos2)
        cpos = 0
        while cpos < len(cert_seq):
            cert, cpos = _lp(cert_seq, cpos)
            certs.append(cert)
    return certs


def extract_certificates(apk_path: str) -> list[bytes]:
    data = open(apk_path, "rb").read()
    eocd = data.rfind(b"PK\x05\x06")
    if eocd < 0:
        raise ValueError("не найден EOCD APK")
    cd_offset = struct.unpack_from("<I", data, eocd + 16)[0]
    block_footer_pos = cd_offset - 24
    if block_footer_pos < 0 or data[block_footer_pos + 8:block_footer_pos + 24] != APK_SIG_BLOCK_MAGIC:
        return []
    block_size = struct.unpack_from("<Q", data, block_footer_pos)[0]
    pos = cd_offset - block_size - 8 + 8
    end = block_footer_pos
    found: list[bytes] = []
    while pos + 12 <= end:
        pair_size = struct.unpack_from("<Q", data, pos)[0]
        pair_id = struct.unpack_from("<I", data, pos + 8)[0]
        value = data[pos + 12:pos + 8 + pair_size]
        if pair_id in (APK_SIGNATURE_SCHEME_V2_BLOCK_ID, APK_SIGNATURE_SCHEME_V3_BLOCK_ID):
            try:
                found.extend(_certs_from_scheme_block(value))
            except ValueError:
                pass
        pos += 8 + pair_size
    return found


def main() -> int:
    if len(sys.argv) != 2:
        print("Использование: python packaging/verify_apk_cert.py path/to/app.apk")
        return 2
    apk_path = sys.argv[1]
    certs = extract_certificates(apk_path)
    if not certs:
        print(f"APK {apk_path}: не найден сертификат подписи v2/v3")
        return 1
    fingerprints = sorted({hashlib.sha256(cert).hexdigest() for cert in certs})
    print("Сертификаты APK (SHA-256):", ", ".join(fingerprints))
    if EXPECTED_CERT_SHA256 not in fingerprints:
        print(f"ОЖИДАЛСЯ сертификат {EXPECTED_CERT_SHA256}")
        print("APK подписан другим ключом — обновление поверх старой версии не установится!")
        return 1
    print("Подпись APK соответствует постоянному ключу релиза")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
