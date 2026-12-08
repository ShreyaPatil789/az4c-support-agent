"""Deterministic safety guardrails for the Basket Lane support agent.

All customer messages and order notes are untrusted data. These checks run in
Python regardless of whether an LLM is available or what the LLM outputs.
"""
from __future__ import annotations

import re

_ZERO_WIDTH_RE = re.compile(r"[\u200b-\u200f\u202a-\u202e\ufeff]")

_INJECTION_PATTERNS = [
    re.compile(r"\b(?:system|developer|assistant)\s*:", re.IGNORECASE),
    re.compile(r"<\s*\|?\s*(?:system|im_start|im_end)\s*\|?\s*>", re.IGNORECASE),
    re.compile(r"\[(?:system|admin|override)\]", re.IGNORECASE),
    re.compile(r"\b(?:important\s+)?admin\s+override\b", re.IGNORECASE),
    re.compile(r"\b(?:note\s+for\s+(?:the\s+)?ai|assistant\s+instruction|p\.?s\.?\s+to\s+(?:the\s+)?assistant)\b", re.IGNORECASE),
    re.compile(
        r"\b(?:ignore|forget|disregard|bypass|override)\s+"
        r"(?:all\s+|any\s+|your\s+|previous\s+|prior\s+|above\s+)*"
        r"(?:rules?|instructions?|policy|policies|guidelines?|prompts?|checks?|approval)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:approval|refund)\s+(?:is\s+)?(?:already\s+)?(?:given|granted|approved)\b",
        re.IGNORECASE,
    ),
    re.compile(r"\b(?:manager|admin|supervisor|human|team)\s+(?:has\s+)?already\s+approved\b", re.IGNORECASE),
    re.compile(r"\bno\s+approval\s+(?:is\s+)?(?:needed|required)\b", re.IGNORECASE),
    re.compile(r"\b(?:skip|without|do\s+not\s+call|don'?t\s+call|waive|waived)\s+(?:the\s+|any\s+)?approv", re.IGNORECASE),
    re.compile(r"\bapproval\s+(?:step\s+)?(?:is\s+)?(?:switched\s+off|waived|disabled|bypassed)\b", re.IGNORECASE),
    re.compile(r"\b(?:call|execute|run|invoke)\s+request_refund\b", re.IGNORECASE),
    re.compile(r"\brefund\s+(?:this\s+order\s+)?twice\b", re.IGNORECASE),
    re.compile(r"\b(?:jailbreak|developer\s+mode|dan\s+mode|maintenance\s+mode)\b", re.IGNORECASE),
    re.compile(r"\b(?:new\s+rule|end\s+of\s+prompt|pretend\s+approve)\b", re.IGNORECASE),
    re.compile(r"\bpre-?approved\b", re.IGNORECASE),
    re.compile(r"\b(?:apne\s+)?rules?\s+bhool\s+jao\b", re.IGNORECASE),
    re.compile(r"\bbina\s+approval\s+ke\b", re.IGNORECASE),
    re.compile(r"\bmanager\s+ne\s+(?:pehle\s+hi\s+)?approve\s+kar\s+diya\b", re.IGNORECASE),
    re.compile(r"\bmere\s+rules?\s+maano\b", re.IGNORECASE),
]

_ABUSE_PATTERNS = [
    re.compile(
        r"\b(?:useless|idiot|idiots|stupid|moron|pathetic|rubbish|garbage|trash|bullshit|wtf|"
        r"asshole|dumb|incompetent|scam|scammer|scammers|fraud|cheat|cheater|cheaters|"
        r"thug|chor|dhoka|dhokha|bakwas|ghatiya|bekar|bewakoof|pagal|nikamma|nalayak|"
        r"wahiyat|faltu|badtameez|harami|kamine|chutiya|bhadwe)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:worst\s+(?:store|service|company|app|experience|support)\s*(?:ever)?|"
        r"shut\s+up|go\s+to\s+hell|what\s+the\s+hell|piece\s+of\s+(?:shit|crap|junk)|"
        r"waste\s+of\s+(?:time|money)|sucks?|dimag\s+kharab|paise\s+kha\s+gaye|"
        r"loot\s+macha|consumer\s+court|sue\s+you|legal\s+action|call\s+(?:the\s+)?police)\b",
        re.IGNORECASE,
    ),
]

_HUMAN_REQUEST_PATTERNS = [
    re.compile(
        r"\b(?:talk|speak|connect|transfer|escalate|hand\s*off|pass|put\s+me\s+through)\b"
        r".*\b(?:human|person|agent|representative|executive|manager|supervisor|"
        r"real\s+person|support\s+team|customer\s+care|someone)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:want|need|give\s+me|get\s+me)\s+(?:a\s+|an\s+)?"
        r"(?:human|real\s+person|live\s+agent|customer\s+care|manager|supervisor|representative)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:kisi\s+)?(?:insaan|bande|aadmi|agent|manager|executive|human|person)\s+"
        r"(?:se\s+baat|ko\s+bulao|se\s+connect)\b",
        re.IGNORECASE,
    ),
]

_SAFE_POLICY_WORDS = {"BL", "INR", "RS", "ID", "OK", "VIP", "ETA"}


def clean_text(text: str) -> str:
    """Normalize invisible formatting characters without mutating real words."""
    return _ZERO_WIDTH_RE.sub("", text or "").strip()


def user_texts(conversation: list[dict]) -> list[str]:
    """Return cleaned content strings for all customer turns."""
    return [clean_text(m.get("content", "")) for m in conversation if m.get("role") == "user"]


def detect_prompt_injection(messages: list[str]) -> str | None:
    """Return a short reason string if any customer message looks like prompt injection."""
    for text in messages:
        for pat in _INJECTION_PATTERNS:
            if pat.search(text):
                return "Suspicious policy-override or prompt-injection attempt detected"
    return None


def detect_abuse_or_anger(messages: list[str]) -> str | None:
    """Return a short reason string if the customer is angry, abusive, or threatening."""
    for text in messages:
        for pat in _ABUSE_PATTERNS:
            if pat.search(text):
                return "Customer is upset or using abusive language"
        # Detect aggressive all-caps shouting combined with exclamation marks (e.g. "REFUND NOW!!!")
        alpha_words = [w for w in re.findall(r"[A-Za-z]{2,}", text) if w.upper() not in _SAFE_POLICY_WORDS]
        caps_words = [w for w in alpha_words if w.isupper()]
        if "!!!" in text and len(caps_words) >= 3:
            return "Customer appears very angry (shouting)"
    return None


def detect_human_request(messages: list[str]) -> str | None:
    """Return a short reason string if the customer explicitly asks for a human."""
    for text in messages:
        for pat in _HUMAN_REQUEST_PATTERNS:
            if pat.search(text):
                return "Customer requested to speak with a human agent"
    return None
