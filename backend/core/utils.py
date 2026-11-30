import re
import socket
import math
from typing import Optional, Dict

GSM7_BASIC = (
    "@Â£$Â¥Ã¨Ã©Ã¹Ã¬Ã²Ã‡\nÃ˜Ã¸\rÃ…Ã¥Î”_Î¦Î“Î›Î©Î Î¨Î£Î˜Îž\x1bÃ†Ã¦ÃŸÃ‰ !\"#Â¤%&'()*+,-./0123456789:;<=>?"
    "Â¡ABCDEFGHIJKLMNOPQRSTUVWXYZÃ„Ã–Ã‘Ãœ`Â¿abcdefghijklmnopqrstuvwxyzÃ¤Ã¶Ã±Ã¼Ã "
)
GSM7_EXTENDED = "^{}\\[~]|â‚¬"

SL_MOBILE_REGEX = re.compile(r'^\+947[01245678]\d{7}$')


def normalize_sri_lankan_phone(raw_phone: str) -> Optional[str]:
    if not raw_phone:
        return None
    cleaned = re.sub(r'[^\d+]', '', str(raw_phone).strip())

    if cleaned.startswith('0094'):
        cleaned = '+94' + cleaned[4:]
    elif cleaned.startswith('94') and len(cleaned) == 11:
        cleaned = '+' + cleaned
    elif cleaned.startswith('0') and len(cleaned) == 10:
        cleaned = '+94' + cleaned[1:]
    elif len(cleaned) == 9 and cleaned.startswith('7'):
        cleaned = '+94' + cleaned

    if SL_MOBILE_REGEX.match(cleaned):
        return cleaned
    return None


def estimate_sms_segments(text: str) -> Dict[str, int | str]:
    if not text:
        return {"encoding": "GSM-7", "length": 0, "segments": 0, "per_segment": 160}

    is_gsm7 = True
    gsm_len = 0
    for ch in text:
        if ch in GSM7_BASIC:
            gsm_len += 1
        elif ch in GSM7_EXTENDED:
            gsm_len += 2
        else:
            is_gsm7 = False
            break

    if is_gsm7:
        if gsm_len <= 160:
            segments = 1
            per_seg = 160
        else:
            segments = math.ceil(gsm_len / 153)
            per_seg = 153
        return {"encoding": "GSM-7", "length": gsm_len, "segments": segments, "per_segment": per_seg}
    else:
        u_len = len(text)
        if u_len <= 70:
            segments = 1
            per_seg = 70
        else:
            segments = math.ceil(u_len / 67)
            per_seg = 67
        return {"encoding": "UNICODE", "length": u_len, "segments": segments, "per_segment": per_seg}


def render_personalized_message(template: str, student_name: str, class_name: str = "") -> str:
    msg = template.replace("{{student_name}}", student_name or "Student")
    msg = msg.replace("{{first_name}}", (student_name.split()[0] if student_name else "Student"))
    msg = msg.replace("{{class_name}}", class_name or "")
    return msg.strip()


def get_local_lan_ip() -> str:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(('8.8.8.8', 80))
        ip = s.getsockname()[0]
    except Exception:
        ip = '127.0.0.1'
    finally:
        s.close()
    return ip