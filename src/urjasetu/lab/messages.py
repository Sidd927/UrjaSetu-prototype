"""Participant message PREVIEWS (FR-MSG-01). MOCK: nothing is sent; no SMS/IVR/DLT integration exists.

Hindi strings are draft translations and require native-speaker review (D-11) before any use.
"""

from __future__ import annotations

from typing import Any

GSM7 = set("@£$¥èéùìòÇ\nØø\rÅåΔ_ΦΓΛΩΠΨΣΘΞÆæßÉ !\"#¤%&'()*+,-./0123456789:;<=>?¡ABCDEFGHIJKLMNOPQRSTUVWXYZÄÖÑÜ§¿abcdefghijklmnopqrstuvwxyzäöñüà")

TEMPLATES: dict[str, dict[str, str]] = {
    "day_ahead_notice": {
        "en": "UrjaSetu: Tomorrow {start}-{end} grid is tight. Can your inverter run your lights/fans then? Reply NO to skip. Backup kept >= {floor}h.",
        "hi": "UrjaSetu: कल {start}-{end} बिजली पर दबाव रहेगा। क्या तब इन्वर्टर से लाइट/पंखे चलाएंगे? मना करने हेतु NO भेजें। बैकअप {floor} घंटे से अधिक रहेगा।",
    },
    "start_request_ep1": {
        "en": "UrjaSetu: Please switch OFF the socket feeding your inverter now until {end}. Lights/fans stay on via battery. Reply STOP anytime.",
        "hi": "UrjaSetu: कृपया अभी से {end} तक इन्वर्टर का मेन स्विच बंद करें। लाइट/पंखे बैटरी से चलेंगे। कभी भी STOP भेजें।",
    },
    "end_reminder_ep1": {
        "en": "UrjaSetu: Thank you! Please switch the inverter socket back ON now so your battery recharges.",
        "hi": "UrjaSetu: धन्यवाद! कृपया अब इन्वर्टर का स्विच वापस चालू करें ताकि बैटरी चार्ज हो।",
    },
    "automated_notice": {
        "en": "UrjaSetu: Your device will pause inverter charging {start}-{end} (auto-resumes). Press the plug button or reply STOP to cancel.",
        "hi": "UrjaSetu: आपका डिवाइस {start}-{end} इन्वर्टर चार्जिंग रोकेगा (स्वतः चालू)। रद्द करने हेतु बटन दबाएँ या STOP भेजें।",
    },
    "outage_cancel": {
        "en": "UrjaSetu: Power cut in your area. Today's request is cancelled; your battery is for your home.",
        "hi": "UrjaSetu: आपके क्षेत्र में बिजली कटौती। आज का अनुरोध रद्द; बैटरी आपके घर के लिए है।",
    },
    "credit_confirmation": {
        "en": "UrjaSetu: You helped {kwh} kWh tonight. Indicative credit Rs {credit} (simulation, no payment).",
        "hi": "UrjaSetu: आज आपने {kwh} kWh मदद की। अनुमानित क्रेडिट रु {credit} (सिमुलेशन, कोई भुगतान नहीं)।",
    },
}
IVR_SCRIPT = {
    "en": "Namaste. This is UrjaSetu. Tonight between {start} and {end} the neighbourhood transformer is overloaded. "
          "Press 1 if you can run lights and fans on your inverter. Press 2 to skip today. Press 9 to stop all requests.",
    "hi": "नमस्ते। यह उर्जासेतु है। आज रात {start} से {end} के बीच ट्रांसफार्मर पर अधिक भार है। "
          "यदि आप इन्वर्टर से लाइट-पंखे चला सकते हैं तो 1 दबाएँ। आज छोड़ने के लिए 2। सभी अनुरोध बंद करने के लिए 9।",
}
MISSED_CALL_OPTOUT = "Give a missed call to 0000-SIMULATED to skip today's request (placeholder number; not a real service)."


def sms_segments(text: str) -> dict[str, Any]:
    gsm = all(c in GSM7 for c in text)
    n = len(text)
    per, multi = (160, 153) if gsm else (70, 67)
    segs = 1 if n <= per else -(-n // multi)
    return {"encoding": "GSM-7" if gsm else "UCS-2", "chars": n, "segments": segs}


def _clock(block: int) -> str:
    return f"{(block // 4) % 24:02d}:{(block % 4) * 15:02d}"


def previews(mechanism: int, start_block: int, end_block: int, floor_h: float, kwh: float = 0.0,
             credit: float = 0.0) -> list[dict[str, Any]]:
    fields = {"start": _clock(start_block), "end": _clock(end_block), "floor": f"{floor_h:g}",
              "kwh": f"{kwh:.2f}", "credit": f"{credit:.0f}"}
    keys = ["day_ahead_notice"]
    keys += ["start_request_ep1", "end_reminder_ep1"] if mechanism == 0 else ["automated_notice"]
    keys += ["outage_cancel", "credit_confirmation"]
    out = []
    for k in keys:
        for lang in ("en", "hi"):
            txt = TEMPLATES[k][lang].format(**fields)
            out.append({"template_id": f"DLT-TEMPLATE-PLACEHOLDER-{k}", "channel": "SMS", "lang": lang, "text": txt,
                        **sms_segments(txt), "mock": True,
                        "review_status": "draft" if lang == "hi" else "draft-en"})
    for lang in ("en", "hi"):
        out.append({"template_id": "IVR-SCRIPT-PLACEHOLDER", "channel": "IVR", "lang": lang,
                    "text": IVR_SCRIPT[lang].format(**fields), "mock": True})
    out.append({"template_id": "MISSED-CALL-PLACEHOLDER", "channel": "MISSED_CALL", "lang": "en",
                "text": MISSED_CALL_OPTOUT, "mock": True})
    return out
