"""Help chat: answers common questions from the FAQ (English or Kinyarwanda); Gemini is used only as a fallback
and only with the FAQ as its knowledge. No chat text is stored."""
import time

from flask import Blueprint, current_app, jsonify, request

from ..ai.gemini_client import AIUnavailable, generate
from ..common import ApiError, field, json_body
from ..services.faq import FALLBACK, FAQ, best_match, suggestions

bp = Blueprint("assistant", __name__, url_prefix="/api")
_hits = {}


def _rate_limit():
    ip = request.remote_addr or "?"
    recent = [t for t in _hits.get(ip, []) if time.time() - t < 60]
    if len(recent) >= 20:
        raise ApiError("Too many questions in one minute. Please wait a moment.", 429)
    recent.append(time.time())
    _hits[ip] = recent


@bp.post("/assistant")
def ask():
    _rate_limit()
    d = json_body()
    q = field(d, "message", maxlen=500)
    lang = field(d, "lang", required=False, default="en", choices=("en", "rw"))
    item, score = best_match(q)
    if item and score >= 2:
        return jsonify({"answer": item[lang], "source": "faq", "topic": item["id"], "suggestions": suggestions(lang)})
    if current_app.config.get("GEMINI_API_KEY"):
        knowledge = "\n".join(f"- {x['en']}" for x in FAQ)
        system = ("You are the AmataShield help assistant. Answer in " + ("Kinyarwanda" if lang == "rw" else "English") +
                  " in at most 4 short sentences, using ONLY the facts below. If the facts do not answer the question, "
                  "say you do not know and suggest sending feedback to the team. Never ask for passwords, PINs or codes.\n"
                  "FACTS:\n" + knowledge)
        try:
            text = generate([{"text": q}], system=system, timeout=20)
            if text:
                return jsonify({"answer": text, "source": "ai", "topic": None, "suggestions": suggestions(lang),
                                "note": "AI answer based on the AmataShield FAQ. Check important details with the team."})
        except AIUnavailable:
            pass
    if item and score >= 1:
        return jsonify({"answer": item[lang], "source": "faq", "topic": item["id"], "suggestions": suggestions(lang)})
    return jsonify({"answer": FALLBACK[lang], "source": "fallback", "topic": None, "suggestions": suggestions(lang)})
