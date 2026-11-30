

import re
import socket
from typing import Optional, Dict, Any

def normalize_sri_lankan_phone(raw_phone: str) -> Optional[str]:
    """
    Normalizes Sri Lankan phone numbers to international standard +947XXXXXXXX.
    Supports: 07XXXXXXXX, 947XXXXXXXX, +947XXXXXXXX, 00947XXXXXXXX, 7XXXXXXXX.
    """
    if not raw_phone:
        return None
        
    cleaned = re.sub(r'[\s\-\(\)\.]', '', str(raw_phone).strip())
    
    if cleaned.startswith('+'):
        cleaned = cleaned[1:]
    elif cleaned.startswith('00'):
        cleaned = cleaned[2:]
        
    if cleaned.startswith('0') and len(cleaned) == 10:
        cleaned = '94' + cleaned[1:]
    elif cleaned.startswith('7') and len(cleaned) == 9:
        cleaned = '94' + cleaned
        
    if re.match(r'^947[0-9]{8}$', cleaned):
        return f"+{cleaned}"
        
    return None


def detect_sri_lankan_carrier(phone_e164: str) -> Dict[str, Any]:
    """
    Detects Sri Lankan telecom operator from mobile prefix.
    Maps to SIM Slot: Dialog -> SIM 1, Mobitel/Hutch/Airtel -> SIM 2.
    """
    if not phone_e164 or len(phone_e164) < 5:
        return {"code": "unknown", "name": "Unknown", "recommended_sim": 1}
        
    # Standard format +947X... -> extract prefix e.g. '77', '71'
    prefix = phone_e164[3:5] if phone_e164.startswith('+94') else phone_e164[2:4]
    
    if prefix in ['77', '76', '74']:
        return {"code": "dialog", "name": "Dialog", "recommended_sim": 1}
    elif prefix in ['71', '70']:
        return {"code": "mobitel", "name": "Mobitel", "recommended_sim": 2}
    elif prefix in ['78', '72']:
        return {"code": "hutch", "name": "Hutch", "recommended_sim": 2}
    elif prefix in ['75']:
        return {"code": "airtel", "name": "Airtel", "recommended_sim": 2}
    else:
        return {"code": "other", "name": "Other", "recommended_sim": 1}


def render_personalized_message(template_str: str, student_or_name=None, class_name: str = "", custom_payload: Optional[Dict[str, Any]] = None) -> str:
    """
    Replaces {name}, {{student_name}}, {class_name}, and any custom CSV column tags
    such as {marks}, {rank}, {fee}, {date} case-insensitively.
    """
    if not template_str:
        return ""

    replacements = {}
    
    # 1. Handle student object or raw string name
    if hasattr(student_or_name, 'full_name'):
        name = student_or_name.full_name or "Student"
        cls = student_or_name.class_name or class_name or ""
    elif isinstance(student_or_name, str) and student_or_name:
        name = student_or_name
        cls = class_name or ""
    else:
        name = "Student"
        cls = class_name or ""

    first_name = name.split()[0] if name else "Student"

    replacements['student_name'] = name
    replacements['name'] = name
    replacements['first_name'] = first_name
    replacements['class_name'] = cls
    replacements['class'] = cls

    # 2. Add custom CSV columns
    if custom_payload and isinstance(custom_payload, dict):
        for k, v in custom_payload.items():
            replacements[k.lower().strip()] = str(v).strip()

    # 3. Replace double curly {{tag}} and single curly {tag}
    result = template_str
    for k, v in replacements.items():
        result = re.sub(rf'\{{\{{\s*{re.escape(k)}\s*\}}\}}', str(v), result, flags=re.IGNORECASE)
        result = re.sub(rf'\{{\s*{re.escape(k)}\s*\}}', str(v), result, flags=re.IGNORECASE)

    return result


def get_local_lan_ip() -> str:
    """Detects active host machine LAN IP for Android pairing."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        lan_ip = s.getsockname()[0]
        s.close()
        return lan_ip
    except Exception:
        return "127.0.0.1"

