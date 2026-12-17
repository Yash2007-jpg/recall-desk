"""RecallDesk - Streamlit frontend.

Backend contract (owned by the backend engineer, unchanged):

    from agent import chat
    result = chat(customer_id=..., message=..., conversation_history=[...])
    # -> {"reply": str, "memories_used": list, "memory_saved": bool}

`conversation_history` is a list of {"role": "user"|"assistant", "content": str}
holding the turns BEFORE the current message.

In live mode only values returned by the backend are shown. Mock mode is a
separate code path, always labelled, and never touches Hindsight.
"""
from __future__ import annotations

import html
import os
import re
import sys
import time
from pathlib import Path

import streamlit as st

APP_DIR = Path(__file__).parent
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

st.set_page_config(page_title="RecallDesk", page_icon="🧠", layout="wide", initial_sidebar_state="expanded")

esc = html.escape

# --------------------------------------------------------------------------- #
# Static data: sample CRM profiles (NOT memories - those come from the backend)
# --------------------------------------------------------------------------- #
CUSTOMERS = {
    "alex": {
        "name": "Alex Morgan",
        "id": "cust_alex_001",
        "plan": "Pro",
        "device": "Gaming laptop",
        "since": "Mar 2024",
        "region": "Toronto, CA",
    },
    "priya": {
        "name": "Priya Nair",
        "id": "cust_priya_002",
        "plan": "Starter",
        "device": "MacBook Air",
        "since": "Nov 2025",
        "region": "Bengaluru, IN",
    },
}

DEMO_PROMPTS = {
    "alex": [
        ("Conversation 1", "I'm using Windows 11. My laptop overheats when gaming. I've already reinstalled my graphics drivers. I prefer short technical instructions."),
        ("Conversation 2", "My laptop is overheating again."),
    ],
    "priya": [
        ("Conversation 1", "My Wi-Fi keeps dropping on my MacBook. I already restarted the router. Please give me detailed explanations."),
        ("Conversation 2", "The Wi-Fi is dropping again."),
    ],
}

CATEGORY_LABELS = {
    "fact": "Customer fact",
    "issue": "Previous issue",
    "attempt": "Troubleshooting attempt",
    "preference": "Preference",
    "resolution": "Past resolution",
}
CATEGORY_ALIASES = {
    "facts": "fact", "profile": "fact", "customer_fact": "fact", "customer": "fact",
    "issues": "issue", "problem": "issue", "support_issue": "issue", "previous_issue": "issue",
    "attempts": "attempt", "troubleshooting": "attempt", "step": "attempt", "failed_solution": "attempt",
    "preferences": "preference", "pref": "preference",
    "resolutions": "resolution", "solution": "resolution", "success": "resolution",
}


# --------------------------------------------------------------------------- #
# Backend loading
# --------------------------------------------------------------------------- #
def load_backend():
    """Return (chat_fn, error_string). Never raises."""
    try:
        from agent import chat  # type: ignore

        return chat, None
    except Exception as exc:  # ImportError, missing API keys at import time, etc.
        return None, f"{type(exc).__name__}: {exc}"


def normalise_memory(item) -> dict:
    """Backend memory items may be strings or dicts; show them as returned."""
    if isinstance(item, dict):
        text = next((str(item[k]) for k in ("text", "content", "memory", "fact", "summary") if item.get(k)), None)
        if text is None:
            text = str(item)
        cat = str(item.get("type") or item.get("category") or item.get("kind") or "").strip().lower()
        cat = CATEGORY_ALIASES.get(cat, cat)
        score = item.get("score") if item.get("score") is not None else item.get("relevance")
        return {"text": text, "category": cat if cat in CATEGORY_LABELS else "", "score": score}
    text = re.sub(r"\s*\|\s*Involving:.*$", "", str(item)).strip()  # Hindsight appends entity tags
    return {"text": text or str(item), "category": "", "score": None}


def call_backend(chat_fn, customer_id: str, message: str, history: list[dict]) -> dict:
    """Call the real backend and convert to a turn record. Never fabricates data."""
    started = time.time()
    try:
        result = chat_fn(customer_id=customer_id, message=message, conversation_history=history)
    except Exception as exc:
        return {"error": f"{type(exc).__name__}: {exc}", "latency": time.time() - started}
    latency = time.time() - started
    if not isinstance(result, dict) or not isinstance(result.get("reply"), str):
        return {"error": "Malformed backend response (expected a dict with a 'reply' string).", "latency": latency}
    used = result.get("memories_used")
    return {
        "reply": result["reply"],
        "memories": [normalise_memory(m) for m in used] if isinstance(used, list) else None,
        "saved": result.get("memory_saved") if isinstance(result.get("memory_saved"), bool) else None,
        "memory_error": result.get("memory_error") or result.get("error"),
        "latency": latency,
    }


# --------------------------------------------------------------------------- #
# MOCK backend - simulated, local to this session, clearly labelled in the UI
# --------------------------------------------------------------------------- #
_STOP = {"the", "and", "have", "with", "that", "this", "when", "again", "been", "from", "about", "please", "just", "into"}


def _stems(text: str) -> set[str]:
    return {w[:5] for w in re.findall(r"[a-z]+", text.lower()) if len(w) > 3 and w not in _STOP}


def _classify(sentence: str) -> str:
    s = sentence.lower()
    if "prefer" in s or "please give" in s or "i like" in s:
        return "preference"
    if re.search(r"already|tried|reinstall|restart|reset|updated", s):
        return "attempt"
    if re.search(r"i'm using|i am using|i use|windows|macos|macbook|linux|android|iphone", s):
        return "fact"
    return "issue"


def mock_chat(customer_id: str, message: str, conversation_history: list[dict]) -> dict:
    started = time.time()
    time.sleep(0.6)  # make the loading state visible
    store = st.session_state.mock_store.setdefault(customer_id, [])
    recalled = [m for m in store if _stems(m["text"]) & _stems(message)]
    if recalled:  # a recalled issue pulls in the customer's stored preferences/facts
        recalled += [m for m in store if m["category"] in ("preference", "fact") and m not in recalled]
    for sentence in re.split(r"(?<=[.!?])\s+", message.strip()):
        if len(sentence) > 8 and not any(m["text"] == sentence for m in store):
            store.append({"text": sentence, "category": _classify(sentence), "score": None})
    if recalled:
        prefs = [m["text"] for m in recalled if m["category"] == "preference"]
        tried = [m["text"] for m in recalled if m["category"] == "attempt"]
        reply = "[MOCK] I can see this isn't new for you."
        if tried:
            reply += " You already tried: “" + tried[0].rstrip(".") + "”, so I'll skip that."
        reply += " Next: 1) clean the vents and fans, 2) cap the frame rate, 3) check the thermal profile."
        if prefs:
            reply += " (Keeping it short, as you prefer.)"
    else:
        reply = ("[MOCK] Thanks for the details. Let's start by checking airflow and thermals. "
                 "I've noted your setup and what you've already tried.")
    return {"reply": reply, "memories": recalled, "saved": True, "memory_error": None, "latency": time.time() - started}


# --------------------------------------------------------------------------- #
# Session state
# --------------------------------------------------------------------------- #
def init_state():
    ss = st.session_state
    ss.setdefault("convs", {})
    ss.setdefault("mock_store", {})
    ss.setdefault("pending_prompt", None)


def get_conv(cid: str) -> dict:
    return st.session_state.convs.setdefault(cid, {"messages": [], "turns": [], "n": 1})


def history_for_backend(conv: dict) -> list[dict]:
    return [{"role": m["role"], "content": m["content"]} for m in conv["messages"] if not m.get("failed")]


# --------------------------------------------------------------------------- #
# Presentation helpers
# --------------------------------------------------------------------------- #
def badge(kind: str, label: str, live: bool = False) -> str:
    return f'<span class="rd-badge {kind}{" live" if live else ""}"><i></i>{esc(label)}</span>'


def retrieval_status(turn: dict | None) -> tuple[str, str]:
    if turn is None:
        return "", "Waiting for first message"
    if turn.get("error") or turn.get("memories") is None:
        return "warn", "Memory unavailable"
    n = len(turn["memories"])
    return ("info", f"Memory retrieved · {n}") if n else ("", "No memories recalled")


def retention_status(turn: dict | None) -> tuple[str, str, str]:
    if turn is None:
        return "", "Waiting for first message", ""
    if turn.get("error"):
        return "err", "Memory operation failed", "The request failed, so nothing is confirmed saved."
    if turn.get("saved") is True:
        return "ok", "Memory saved", ""
    if turn.get("saved") is False:
        if turn.get("memory_error"):
            return "err", "Memory operation failed", str(turn["memory_error"])
        return "warn", "Not saved", "Backend reported memory_saved = False: either nothing new to store, or the save failed."
    return "warn", "Memory unavailable", "Backend did not report a retention status."


def render_memory_item(mem: dict, mock: bool) -> str:
    cat = CATEGORY_LABELS.get(mem["category"], "Recalled memory")
    score = f'<div class="sub">relevance {esc(str(mem["score"]))}</div>' if mem.get("score") is not None else ""
    return (f'<div class="rd-mem{" mock" if mock else ""}"><div class="cat">{esc(cat)}{" · simulated" if mock else ""}</div>'
            f'<p>{esc(mem["text"])}</p>{score}</div>')


def memory_panel_html(conv: dict, mock: bool) -> str:
    turns = conv["turns"]
    last = turns[-1] if turns else None
    if last is not None:
        mock = last.get("mode") == "mock"  # label by how the turn was actually produced
    rk, rl = retrieval_status(last)
    sk, sl, sdetail = retention_status(last)
    parts = [
        '<div class="rd-mem-panel">',
        f'<div class="rd-mem-head"><span class="rd-mem-title">Memory</span>'
        f'{badge("warn", "Mock") if mock else badge("ok", "Live", live=True)}</div>',
        '<div class="rd-note">What the agent recalled and stored, as reported by the backend.</div>',
        f'<div class="rd-stats"><div><b>{sum(len(t.get("memories") or []) for t in turns)}</b><span>Recalled</span></div>'
        f'<div><b>{sum(1 for t in turns if t.get("saved") is True)}</b><span>Saved</span></div>'
        f'<div><b>{len(turns)}</b><span>Messages</span></div></div>',
        f'<div class="rd-status-row"><span class="k">Retrieval</span>{badge(rk, rl)}</div>',
        f'<div class="rd-status-row"><span class="k">Retention</span>{badge(sk, sl)}</div>',
    ]
    if sdetail:
        parts.append(f'<div class="rd-note">{esc(sdetail)}</div>')

    parts.append('<div class="rd-label">Recalled for the latest message</div>')
    mems = (last or {}).get("memories") or []
    if mems:
        categorised = [m for m in mems if m["category"]]
        for key, label in CATEGORY_LABELS.items():
            group = [m for m in categorised if m["category"] == key]
            if group:
                parts.append(f'<div class="rd-note">{esc(label)}s</div>')
                parts += [render_memory_item(m, mock) for m in group]
        parts += [render_memory_item(m, mock) for m in mems if not m["category"]]
    elif last is None:
        parts.append('<div class="rd-none">Send a message to see what the agent remembers.</div>')
    elif last.get("memories") is None:
        parts.append('<div class="rd-none">Memory is unavailable for this message.</div>')
    else:
        parts.append('<div class="rd-none">No stored memories matched this message.</div>')

    parts.append('<div class="rd-label">Retention log</div>')
    if turns:
        for t in reversed(turns[-8:]):
            kind, label, _ = retention_status(t)
            snippet = esc(t["user"][:60] + ("…" if len(t["user"]) > 60 else ""))
            parts.append(f'<div class="rd-log"><span class="t">{snippet}</span>{badge(kind, label.replace("Memory ", ""))}</div>')
    else:
        parts.append('<div class="rd-none">Nothing yet.</div>')
    parts.append("</div>")
    return "".join(parts)


def render_message(msg: dict):
    avatar = "🧑" if msg["role"] == "user" else "🤖"
    with st.chat_message(msg["role"], avatar=avatar):
        if msg.get("failed") or msg.get("error"):
            st.markdown(f'<span class="rd-msg-err">{esc(msg["content"])}</span>', unsafe_allow_html=True)
        else:
            st.markdown(msg["content"])
        if msg["role"] == "assistant" and msg.get("mode"):
            lat = f' · {msg["latency"]:.1f}s' if msg.get("latency") else ""
            n = msg.get("n_mem")
            chip = ""
            if n is not None:
                chip = (f'<span class="rd-chip info">🧠 Used {n} memor{"y" if n == 1 else "ies"}</span>' if n
                        else '<span class="rd-chip">No memories used</span>')
            st.markdown(f'<div class="rd-msg-meta">{chip}<span>{"MOCK reply" if msg["mode"] == "mock" else "Live reply"}{lat}</span></div>',
                        unsafe_allow_html=True)


# --------------------------------------------------------------------------- #
# App
# --------------------------------------------------------------------------- #
init_state()
css_path = APP_DIR / "assets" / "style.css"
if css_path.exists():
    st.markdown(f"<style>{css_path.read_text(encoding='utf-8')}</style>", unsafe_allow_html=True)

chat_fn, import_error = load_backend()
backend_ok = chat_fn is not None
force_mock = os.getenv("RECALLDESK_MOCK") == "1"

# ---- Sidebar -------------------------------------------------------------- #
with st.sidebar:
    st.markdown('<div class="rd-brand"><div class="rd-logo">R</div><div><div class="rd-brand-name">RecallDesk</div>'
                '<div class="rd-brand-sub">Support with memory</div></div></div>', unsafe_allow_html=True)

    st.markdown('<div class="rd-label">Customer</div>', unsafe_allow_html=True)
    cid_key = st.selectbox("Customer", list(CUSTOMERS), format_func=lambda k: CUSTOMERS[k]["name"], label_visibility="collapsed")
    cust = CUSTOMERS[cid_key]
    backend_id = cust["id"]
    conv = get_conv(cid_key)

    st.markdown(
        f'<div class="rd-card"><div class="rd-profile-name">{esc(cust["name"])}</div>'
        f'<div class="rd-profile-id">ID {esc(cust["id"])}</div><div style="height:8px"></div>'
        f'<div class="rd-kv"><span>Plan</span><span>{esc(cust["plan"])}</span></div>'
        f'<div class="rd-kv"><span>Device</span><span>{esc(cust["device"])}</span></div>'
        f'<div class="rd-kv"><span>Customer since</span><span>{esc(cust["since"])}</span></div>'
        f'<div class="rd-kv"><span>Region</span><span>{esc(cust["region"])}</span></div></div>',
        unsafe_allow_html=True,
    )

    st.markdown('<div class="rd-label">Conversation</div>', unsafe_allow_html=True)
    n_msgs = len(conv["messages"])
    status = badge("", "Not started") if n_msgs == 0 else badge("ok", f"Active · {n_msgs} messages", live=True)
    st.markdown(f'<div class="rd-card"><div class="rd-kv"><span>Session</span><span>#{conv["n"]}</span></div>'
                f'<div class="rd-kv"><span>Status</span><span>{status}</span></div></div>', unsafe_allow_html=True)
    if st.button("＋ New conversation", use_container_width=True):
        conv.update({"messages": [], "turns": [], "n": conv["n"] + 1})
        st.rerun()
    st.caption("Starting a new conversation clears this chat view only. Stored memories stay in the backend.")

    st.markdown('<div class="rd-label">Backend</div>', unsafe_allow_html=True)
    if backend_ok and not force_mock:
        use_mock = st.toggle("Use mock backend", value=False, help="Simulated replies and memories. Nothing is sent to Hindsight.")
    else:
        use_mock = True
        st.toggle("Use mock backend", value=True, disabled=True)
    st.markdown(badge("warn", "Mock mode") if use_mock else badge("ok", "Live · agent.chat", live=True), unsafe_allow_html=True)

    demos = DEMO_PROMPTS.get(cid_key, [])
    if demos:
        st.markdown('<div class="rd-label">Demo script</div>', unsafe_allow_html=True)
        for label, text in demos:
            if st.button(label, key=f"demo_{cid_key}_{label}", use_container_width=True, help=text):
                st.session_state.pending_prompt = text

# ---- Main ----------------------------------------------------------------- #
chat_col, mem_col = st.columns([2.6, 1.2], gap="large")

typed = st.chat_input(f"Message as {cust['name']}…")
prompt = typed or st.session_state.pending_prompt
st.session_state.pending_prompt = None

with chat_col:
    st.markdown(
        f'<div class="rd-topbar"><div><div class="rd-title">{esc(cust["name"])}</div>'
        f'<div class="rd-subtitle">Support conversation #{conv["n"]}</div></div></div>',
        unsafe_allow_html=True,
    )
    if use_mock:
        reason = ""
        if force_mock:
            reason = ": forced by RECALLDESK_MOCK=1"
        elif not backend_ok:
            reason = ": backend not available"
        st.markdown(f'<div class="rd-banner mock"><b>MOCK MODE{esc(reason)}.</b> Replies and memories are simulated '
                    f'locally. Nothing is read from or written to Hindsight.</div>', unsafe_allow_html=True)
        if import_error and not force_mock:
            st.markdown(f'<div class="rd-banner err">Could not import <code>agent.chat</code>: {esc(import_error)}</div>',
                        unsafe_allow_html=True)
            if st.button("Retry backend import"):
                st.rerun()
    else:
        st.markdown('<div class="rd-banner live"><b>LIVE</b> Connected to <code>agent.chat</code>. '
                    'All memory data shown comes from the backend.</div>', unsafe_allow_html=True)

    if not conv["messages"] and not prompt:
        st.markdown('<div class="rd-empty"><div class="rd-empty-icon">🧠</div><b>How can RecallDesk help?</b>'
                    'Describe the problem below, or try a starter. The agent recalls past context '
                    'and stores new details.</div>', unsafe_allow_html=True)
        starters = ["My laptop keeps overheating", "My Wi-Fi keeps dropping", "An app crashes when I open it"]
        for col, text in zip(st.columns(len(starters)), starters):
            col.button(text, key=f"starter_{text}", use_container_width=True,
                       on_click=lambda t=text: st.session_state.update(pending_prompt=t))
    for m in conv["messages"]:
        render_message(m)

    if prompt:
        history = history_for_backend(conv)
        user_msg = {"role": "user", "content": prompt}
        conv["messages"].append(user_msg)
        render_message(user_msg)
        with st.chat_message("assistant", avatar="🤖"):
            with st.spinner("Recalling memories and drafting a reply…"):
                if use_mock:
                    try:
                        turn = mock_chat(backend_id, prompt, history)
                    except Exception as exc:
                        turn = {"error": f"{type(exc).__name__}: {exc}", "latency": 0.0}
                else:
                    turn = call_backend(chat_fn, backend_id, prompt, history)
        mode = "mock" if use_mock else "live"
        turn.update({"user": prompt, "mode": mode})
        conv["turns"].append(turn)
        if turn.get("error"):
            user_msg["failed"] = True
            conv["messages"].append({"role": "assistant", "content": f"Request failed: {turn['error']}",
                                     "error": True, "failed": True})
        else:
            conv["messages"].append({"role": "assistant", "content": turn["reply"], "mode": mode,
                                     "latency": turn["latency"],
                                     "n_mem": len(turn["memories"]) if turn.get("memories") is not None else None})
        st.rerun()  # redraw chat in order, with the updated memory panel

with mem_col:
    st.markdown(memory_panel_html(conv, use_mock), unsafe_allow_html=True)
