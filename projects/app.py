import io
import json
import re
import time
import uuid
import urllib.parse
import importlib
import streamlit as st
import streamlit.components.v1 as components
import rag_pipeline
from document_processor import extract_text_from_file, image_to_base64

importlib.reload(rag_pipeline)

st.set_page_config(page_title="Hello, How can I help you!", layout="wide")

# Browser ke LocalStorage se sirf isi device ki chats load karein
components.html(
    """
    <script>
    const parentWin = window.parent;
    const url = new URL(parentWin.location.href);
    if (!url.searchParams.has("browser_synced")) {
        const saved = parentWin.localStorage.getItem("novi_private_chats") || "{}";
        url.searchParams.set("browser_synced", "1");
        url.searchParams.set("init_chats", saved);
        parentWin.location.replace(url.toString());
    }
    </script>
    """,
    height=0
)

if "all_chats" not in st.session_state:
    raw_init = st.query_params.get("init_chats", "{}")
    try:
        st.session_state.all_chats = json.loads(raw_init)
    except Exception:
        st.session_state.all_chats = {}
    if "init_chats" in st.query_params:
        del st.query_params["init_chats"]

if "is_temp_chat" not in st.session_state:
    st.session_state.is_temp_chat = False

if "temp_messages" not in st.session_state:
    st.session_state.temp_messages = []

if "renaming_chat_id" not in st.session_state:
    st.session_state.renaming_chat_id = None

if "current_chat_id" not in st.session_state:
    if st.session_state.all_chats:
        st.session_state.current_chat_id = list(st.session_state.all_chats.keys())[-1]
    else:
        new_id = str(uuid.uuid4())[:8]
        st.session_state.current_chat_id = new_id
        st.session_state.all_chats[new_id] = {"title": "New Chat", "messages": [], "custom_title": False}

if "doc_context" not in st.session_state:
    st.session_state.doc_context = ""

if "image_b64" not in st.session_state:
    st.session_state.image_b64 = None

if "edit_index" not in st.session_state:
    st.session_state.edit_index = None

if "quick_prompt" not in st.session_state:
    st.session_state.quick_prompt = None

if "feedback" not in st.session_state:
    st.session_state.feedback = {}


def save_to_browser_storage():
    encoded = urllib.parse.quote(json.dumps(st.session_state.all_chats, ensure_ascii=False))
    components.html(
        f"""
        <script>
        window.parent.localStorage.setItem("novi_private_chats", decodeURIComponent("{encoded}"));
        </script>
        """,
        height=0
    )


def sync_current_chat():
    if st.session_state.is_temp_chat:
        st.session_state.temp_messages = st.session_state.messages
        return

    cid = st.session_state.current_chat_id
    msgs = st.session_state.messages
    existing = st.session_state.all_chats.get(cid, {"title": "New Chat", "messages": [], "custom_title": False})
    custom = existing.get("custom_title", False)
    title = existing.get("title", "New Chat")

    if not custom:
        for m in msgs:
            if m["role"] == "user":
                raw = m["content"].strip()
                title = raw[:25] + ("..." if len(raw) > 25 else "")
                break

    st.session_state.all_chats[cid] = {
        "title": title,
        "messages": msgs,
        "custom_title": custom
    }
    save_to_browser_storage()


@st.cache_data(show_spinner=False)
def cached_extract_text(file_bytes, file_name):
    bio = io.BytesIO(file_bytes)
    bio.name = file_name
    return extract_text_from_file(bio)


@st.cache_data(show_spinner=False)
def cached_image_b64(file_bytes):
    return image_to_base64(file_bytes)


def typing_effect(generator, placeholder, delay=0.015):
    """
    AI ka reply word-by-word live type hota hua dikhata hai (✍️ + ▌ cursor).
    """
    full_response = ""
    for chunk in generator:
        for piece in re.split(r"(\s+)", chunk):
            if not piece:
                continue
            full_response += piece
            placeholder.markdown(full_response + "▌")
            if piece.strip():
                time.sleep(delay)
    placeholder.markdown(full_response)
    return full_response


ACTION_BAR_TEMPLATE = """
<style>
  html, body { margin: 0; padding: 0; background: transparent; font-family: "Source Sans Pro", sans-serif; }
  .bar { display: flex; gap: 8px; align-items: center; padding: 4px 0; }
  button { background: transparent; border: 1px solid rgba(128,128,128,0.45); border-radius: 8px;
           padding: 5px 10px; cursor: pointer; font-size: 14px; color: inherit; line-height: 1.2; }
  button:hover { border-color: #ff4b4b; }
  button.on { border-color: #ff4b4b; background: rgba(255,75,75,0.15); }
  #msg { font-size: 13px; opacity: 0.85; }
  .nofb { display: none; }
</style>
<div class="bar">
  <button id="copy">📋 Copy</button>
  <button id="like" class="__FB_CLASS__">👍</button>
  <button id="dislike" class="__FB_CLASS__">👎</button>
  <span id="msg"></span>
</div>
<script>
  const TEXT = __TEXT__;
  const FB_KEY = __KEY__;
  const copyBtn = document.getElementById("copy");
  const likeBtn = document.getElementById("like");
  const dislikeBtn = document.getElementById("dislike");
  const msgEl = document.getElementById("msg");

  // Streamlit ke theme ka text color use karo (dark/light dono mein sahi dikhe)
  try {
    const app = window.parent.document.querySelector(".stApp") || window.parent.document.body;
    document.body.style.color = window.parent.getComputedStyle(app).color;
  } catch (e) {}

  function flash(text) {
    msgEl.textContent = text;
    if (text) { setTimeout(function () { msgEl.textContent = ""; }, 1800); }
  }

  async function copyText(text) {
    try { await navigator.clipboard.writeText(text); return true; } catch (e) {}
    try { await window.parent.navigator.clipboard.writeText(text); return true; } catch (e) {}
    try {
      const ta = document.createElement("textarea");
      ta.value = text;
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.focus();
      ta.select();
      const ok = document.execCommand("copy");
      document.body.removeChild(ta);
      return ok;
    } catch (e) { return false; }
  }

  copyBtn.onclick = async function () {
    const ok = await copyText(TEXT);
    copyBtn.textContent = ok ? "✅ Copied" : "⚠️ Failed";
    setTimeout(function () { copyBtn.textContent = "📋 Copy"; }, 1500);
  };

  function getFb() { try { return window.parent.localStorage.getItem(FB_KEY); } catch (e) { return null; } }
  function setFb(v) {
    try {
      if (v) { window.parent.localStorage.setItem(FB_KEY, v); }
      else { window.parent.localStorage.removeItem(FB_KEY); }
    } catch (e) {}
  }
  function paint() {
    const f = getFb();
    likeBtn.classList.toggle("on", f === "like");
    dislikeBtn.classList.toggle("on", f === "dislike");
  }
  likeBtn.onclick = function () {
    const now = getFb() === "like" ? null : "like";
    setFb(now); paint();
    flash(now ? "Thanks for your feedback! 👍" : "");
  };
  dislikeBtn.onclick = function () {
    const now = getFb() === "dislike" ? null : "dislike";
    setFb(now); paint();
    flash(now ? "Feedback noted! We'll improve. 👎" : "");
  };
  if (FB_KEY) { paint(); }
</script>
"""


def action_bar_html(text, fb_key=None):
    """
    Copy (asli clipboard copy) + Like + Dislike buttons ka HTML.
    fb_key=None ho to sirf Copy button dikhta hai (user ke message ke liye).
    """
    safe_text = json.dumps(text).replace("</", "<\\/")
    safe_key = json.dumps(fb_key or "").replace("</", "<\\/")
    html = ACTION_BAR_TEMPLATE.replace("__TEXT__", safe_text).replace("__KEY__", safe_key)
    return html.replace("__FB_CLASS__", "" if fb_key else "nofb")


# Top Header + Right Side Temporary Chat Checkbox
head_col, temp_col = st.columns([7.8, 2.2])
with head_col:
    st.title("Hello, How can I help you!")
    st.caption("Upload your documents (PDF, DOCX, TXT), images, or chat via text or voice in any language!")
with temp_col:
    st.write("")
    temp_checked = st.checkbox(
        "🕵️ Temporary Chat",
        value=st.session_state.is_temp_chat,
        help="Tick karein: Yeh chat history mein save nahi hogi"
    )
    if temp_checked != st.session_state.is_temp_chat:
        st.session_state.is_temp_chat = temp_checked
        st.session_state.temp_messages = []
        st.session_state.edit_index = None
        st.session_state.feedback = {}
        st.rerun()

if st.session_state.is_temp_chat:
    st.session_state.messages = st.session_state.temp_messages
    st.info("🕵️ **Temporary Chat:** Yeh chat save nahi ho rahi hai. Untick karte hi yeh mit jayegi.")
else:
    current_chat = st.session_state.all_chats.get(
        st.session_state.current_chat_id,
        {"title": "New Chat", "messages": [], "custom_title": False}
    )
    st.session_state.messages = current_chat["messages"]

with st.sidebar:
    if st.button("➕ New Chat", use_container_width=True):
        st.session_state.is_temp_chat = False
        st.session_state.temp_messages = []
        new_id = str(uuid.uuid4())[:8]
        st.session_state.current_chat_id = new_id
        st.session_state.all_chats[new_id] = {"title": "New Chat", "messages": [], "custom_title": False}
        st.session_state.messages = []
        st.session_state.edit_index = None
        st.session_state.feedback = {}
        st.session_state.renaming_chat_id = None
        save_to_browser_storage()
        st.rerun()

    st.divider()
    st.header("Document Upload")
    uploaded_file = st.file_uploader(
        "Choose a file (PDF, DOCX, TXT)",
        type=["pdf", "docx", "txt"]
    )

    if uploaded_file is not None:
        with st.spinner("Reading document..."):
            st.session_state.doc_context = cached_extract_text(
                uploaded_file.getvalue(),
                uploaded_file.name
            )
        st.success(f"'{uploaded_file.name}' loaded successfully!")
    else:
        st.session_state.doc_context = ""

    st.divider()
    st.header("🖼️ Image Upload")
    image_file = st.file_uploader(
        "Upload an image, or press Ctrl+V to paste",
        type=["png", "jpg", "jpeg", "webp"],
        key="image_uploader"
    )

    if image_file is not None:
        with st.spinner("Preparing image..."):
            st.session_state.image_b64 = cached_image_b64(image_file.getvalue())
        if st.session_state.image_b64:
            st.image(image_file, use_container_width=True)
            st.success("Image ready! Image ke baare mein poochoge tabhi chatbot ise dekhega.")
        else:
            st.error("Yeh image padh nahi paye. Doosri image try karein.")
    else:
        st.session_state.image_b64 = None

    st.divider()
    st.subheader("💬 Recent Chats")
    chat_ids = list(st.session_state.all_chats.keys())[::-1]
    for cid in chat_ids:
        chat_info = st.session_state.all_chats[cid]
        is_active = (not st.session_state.is_temp_chat) and (cid == st.session_state.current_chat_id)

        if st.session_state.renaming_chat_id == cid:
            new_name = st.text_input(
                "Rename chat:",
                value=chat_info["title"],
                key=f"rename_in_{cid}",
                label_visibility="collapsed"
            )
            r_save, r_cancel = st.columns(2)
            with r_save:
                if st.button("Save", key=f"rsave_{cid}", use_container_width=True):
                    if new_name.strip():
                        st.session_state.all_chats[cid]["title"] = new_name.strip()
                        st.session_state.all_chats[cid]["custom_title"] = True
                        save_to_browser_storage()
                    st.session_state.renaming_chat_id = None
                    st.rerun()
            with r_cancel:
                if st.button("Cancel", key=f"rcancel_{cid}", use_container_width=True):
                    st.session_state.renaming_chat_id = None
                    st.rerun()
        else:
            label = f"🟢 {chat_info['title']}" if is_active else chat_info["title"]
            c_title, c_menu = st.columns([8, 2])
            with c_title:
                if st.button(label, key=f"open_{cid}", use_container_width=True):
                    st.session_state.is_temp_chat = False
                    st.session_state.temp_messages = []
                    st.session_state.current_chat_id = cid
                    st.session_state.edit_index = None
                    st.session_state.feedback = {}
                    st.session_state.renaming_chat_id = None
                    st.rerun()
            with c_menu:
                with st.popover("⋮"):
                    if st.button("✏️ Rename", key=f"ren_btn_{cid}", use_container_width=True):
                        st.session_state.renaming_chat_id = cid
                        st.rerun()
                    if st.button("🗑️ Delete", key=f"del_btn_{cid}", use_container_width=True):
                        del st.session_state.all_chats[cid]
                        if not st.session_state.all_chats:
                            new_id = str(uuid.uuid4())[:8]
                            st.session_state.all_chats[new_id] = {"title": "New Chat", "messages": [], "custom_title": False}
                            st.session_state.current_chat_id = new_id
                        elif st.session_state.current_chat_id == cid:
                            st.session_state.current_chat_id = list(st.session_state.all_chats.keys())[-1]
                        save_to_browser_storage()
                        st.rerun()

if st.session_state.doc_context:
    st.markdown("**Quick Actions:**")
    c1, c2, c3 = st.columns(3)
    with c1:
        if st.button("Summarize Document"):
            st.session_state.quick_prompt = "Give me a clear summary of this document."
    with c2:
        if st.button("Extract Key Points"):
            st.session_state.quick_prompt = "List the 5 most important key points from this document."
    with c3:
        if st.button("Generate Quiz"):
            st.session_state.quick_prompt = "Create 3 short interactive questions and answers from this document."

if st.session_state.image_b64:
    if st.button("🖼️ Describe this image"):
        st.session_state.quick_prompt = "Describe this image in detail."

for idx, msg in enumerate(st.session_state.messages):
    with st.chat_message(msg["role"]):
        if msg["role"] == "user":
            if st.session_state.edit_index == idx:
                edited_text = st.text_input(
                    "Edit your message:",
                    value=msg["content"],
                    key=f"edit_input_{idx}"
                )
                col_save, col_cancel = st.columns([1, 5])
                with col_save:
                    if st.button("Save", key=f"save_{idx}"):
                        st.session_state.messages = st.session_state.messages[:idx]
                        st.session_state.messages.append({"role": "user", "content": edited_text})
                        st.session_state.edit_index = None
                        st.session_state.regenerate = True
                        sync_current_chat()
                        st.rerun()
                with col_cancel:
                    if st.button("Cancel", key=f"cancel_{idx}"):
                        st.session_state.edit_index = None
                        st.rerun()
            else:
                col_msg, col_copy, col_edit = st.columns([8, 1, 1])
                with col_msg:
                    if msg.get("has_image"):
                        st.caption("🖼️ Image attached")
                    st.markdown(msg["content"])
                with col_copy:
                    components.html(action_bar_html(msg["content"]), height=46)
                with col_edit:
                    if st.button("✏️ Edit", key=f"edit_{idx}", help="Edit message"):
                        st.session_state.edit_index = idx
                        st.rerun()
        else:
            # Reply upar, uske neeche Copy / Like / Dislike buttons
            st.markdown(msg["content"])
            chat_key = "temp" if st.session_state.is_temp_chat else st.session_state.current_chat_id
            components.html(action_bar_html(msg["content"], f"novi_fb_{chat_key}_{idx}"), height=46)

if st.session_state.get("regenerate", False):
    st.session_state.regenerate = False
    last_user_msg = st.session_state.messages[-1]["content"]
    with st.chat_message("assistant"):
        placeholder = st.empty()
        placeholder.markdown("*Typing...*")
        use_image = bool(st.session_state.image_b64) and rag_pipeline.needs_image(
            last_user_msg, st.session_state.messages[:-1]
        )
        if use_image:
            st.session_state.messages[-1]["has_image"] = True
        else:
            st.session_state.messages[-1].pop("has_image", None)
        full_response = typing_effect(
            rag_pipeline.ask_groq_stream(
                last_user_msg,
                st.session_state.doc_context,
                st.session_state.messages,
                st.session_state.image_b64 if use_image else None
            ),
            placeholder
        )
    st.session_state.messages.append({"role": "assistant", "content": full_response})
    sync_current_chat()
    st.rerun()

user_query = st.chat_input("Type your message here...")

# ---------------------------------------------------------------
# Mic button (voice typing) + Ctrl+V image paste
# ---------------------------------------------------------------
components.html(
    """
    <script>
    const P = window.parent;
    const doc = P.document;
    const SPEECH_LANG = "en-IN";   // Hindi ke liye "hi-IN", Kannada "kn-IN", Tamil "ta-IN", Telugu "te-IN"

    // Purana script/button (agar pichli baar chala tha) saaf karo
    if (P.__noviCleanup) { try { P.__noviCleanup(); } catch (e) {} }

    // Mic ke liye chhota style (listening ke time laal pulse)
    if (!doc.getElementById("novi-mic-style")) {
        const st = doc.createElement("style");
        st.id = "novi-mic-style";
        st.textContent = `
        @keyframes noviPulse {
            0% { box-shadow: 0 0 0 0 rgba(255,75,75,0.6); }
            70% { box-shadow: 0 0 0 10px rgba(255,75,75,0); }
            100% { box-shadow: 0 0 0 0 rgba(255,75,75,0); }
        }
        .novi-mic-btn { background: transparent; border: none; cursor: pointer; padding: 6px;
            border-radius: 50%; display: flex; align-items: center; justify-content: center;
            color: inherit; opacity: 0.7; margin-right: 4px; }
        .novi-mic-btn:hover { opacity: 1; }
        .novi-mic-btn.listening { color: #ff4b4b; opacity: 1; animation: noviPulse 1.2s infinite; }
        `;
        doc.head.appendChild(st);
    }

    const micSVG = `
    <svg width="20" height="20" viewBox="0 0 24 24" fill="currentColor" xmlns="http://www.w3.org/2000/svg">
        <path d="M12 14C13.66 14 15 12.66 15 11V5C15 3.34 13.66 2 12 2C10.34 2 9 3.34 9 5V11C9 12.66 10.34 14 12 14Z"/>
        <path d="M17 11C17 13.76 14.76 16 12 16C9.24 16 7 13.76 7 11H5C5 14.53 7.61 17.43 11 17.92V21H13V17.92C16.39 17.43 19 14.53 19 11H17Z"/>
    </svg>`;

    let micBtn = null;
    let recognition = null;

    function getTextArea() {
        return doc.querySelector('[data-testid="stChatInput"] textarea');
    }

    // Chat box mein text likhne ka sahi tareeka (Streamlit/React ko pata chale)
    function setBoxText(text) {
        const ta = getTextArea();
        if (!ta) return;
        const setter = Object.getOwnPropertyDescriptor(P.HTMLTextAreaElement.prototype, "value").set;
        setter.call(ta, text);
        ta.dispatchEvent(new P.Event("input", { bubbles: true }));
    }

    function updateBtn(isOn) {
        if (!micBtn) return;
        micBtn.classList.toggle("listening", isOn);
        micBtn.title = isOn ? "Click to stop" : "Voice Typing";
        const ta = getTextArea();
        if (ta) ta.placeholder = isOn ? "Listening... speak now" : "Type your message here...";
    }

    function startListening() {
        const SR = P.SpeechRecognition || P.webkitSpeechRecognition;
        if (!SR) {
            P.alert("Voice typing works in Chrome, Edge, or Safari.");
            return;
        }
        const ta = getTextArea();
        const baseText = ta && ta.value ? ta.value.trim() + " " : "";

        recognition = new SR();
        recognition.lang = SPEECH_LANG;
        recognition.interimResults = true;   // live text ke liye
        recognition.continuous = false;      // 1 baar bolne ke baad apne aap OFF

        recognition.onstart = function () { updateBtn(true); };

        recognition.onresult = function (event) {
            let transcript = "";
            for (let i = 0; i < event.results.length; i++) {
                transcript += event.results[i][0].transcript;
            }
            setBoxText(baseText + transcript);
        };

        const finish = function () {
            recognition = null;
            updateBtn(false);
            const t = getTextArea();
            if (t) t.focus();
        };
        recognition.onerror = finish;
        recognition.onend = finish;

        try { recognition.start(); } catch (e) { finish(); }
    }

    function toggleMic(e) {
        e.preventDefault();
        e.stopPropagation();
        if (recognition) {
            recognition.stop();      // dobara click = OFF
        } else {
            startListening();        // click = ON
        }
    }

    // Mic button ko Send (Enter) button ke bilkul bagal mein lagao
    function ensureMic() {
        const chatInput = doc.querySelector('[data-testid="stChatInput"]');
        if (!chatInput) return;
        if (micBtn && chatInput.contains(micBtn)) return;

        const submitBtn = chatInput.querySelector('button[data-testid="stChatInputSubmitButton"]')
                       || chatInput.querySelector("button");

        micBtn = doc.createElement("button");
        micBtn.type = "button";
        micBtn.className = "novi-mic-btn";
        micBtn.title = "Voice Typing";
        micBtn.innerHTML = micSVG;
        micBtn.onclick = toggleMic;

        if (submitBtn && submitBtn.parentNode) {
            submitBtn.parentNode.insertBefore(micBtn, submitBtn);
        } else {
            chatInput.appendChild(micBtn);
        }
    }

    // Ctrl+V se image paste: clipboard ki image ko sidebar ke image uploader mein daal do
    function onPaste(e) {
        const items = (e.clipboardData && e.clipboardData.items) || [];
        for (const item of items) {
            if (item.kind === "file" && item.type.startsWith("image/")) {
                const blob = item.getAsFile();
                if (!blob) continue;
                const input = Array.from(doc.querySelectorAll('input[type="file"]'))
                    .find(i => (i.accept || "").toLowerCase().includes("png"));
                if (!input) return;
                const ext = (item.type.split("/")[1] || "png").replace("jpeg", "jpg");
                const file = new P.File([blob], "pasted_image_" + Date.now() + "." + ext, { type: item.type });
                const dt = new P.DataTransfer();
                dt.items.add(file);
                input.files = dt.files;
                input.dispatchEvent(new P.Event("change", { bubbles: true }));
                e.preventDefault();
                return;
            }
        }
    }
    doc.addEventListener("paste", onPaste, true);

    ensureMic();
    const timer = setInterval(ensureMic, 500);   // Streamlit rerun ke baad button wapas lagata rahega

    P.__noviCleanup = function () {
        clearInterval(timer);
        doc.removeEventListener("paste", onPaste, true);
        if (recognition) { try { recognition.stop(); } catch (e) {} }
        doc.querySelectorAll(".novi-mic-btn").forEach(b => b.remove());
    };
    </script>
    """,
    height=0
)

if st.session_state.quick_prompt:
    user_query = st.session_state.quick_prompt
    st.session_state.quick_prompt = None

if user_query:
    # Image tabhi bhejo jab sawal image ke baare mein ho (ya uska follow-up ho)
    has_image = False
    if st.session_state.image_b64:
        with st.spinner("Sawal samajh raha hoon..."):
            has_image = rag_pipeline.needs_image(user_query, st.session_state.messages)
    user_msg = {"role": "user", "content": user_query}
    if has_image:
        user_msg["has_image"] = True
    st.session_state.messages.append(user_msg)
    sync_current_chat()
    with st.chat_message("user"):
        col_msg, col_copy, col_edit = st.columns([8, 1, 1])
        with col_msg:
            if has_image:
                st.caption("🖼️ Image attached")
            st.markdown(user_query)
        with col_copy:
            components.html(action_bar_html(user_query), height=46)
        with col_edit:
            st.button("✏️ Edit", key=f"edit_new_{len(st.session_state.messages)}")

    with st.chat_message("assistant"):
        placeholder = st.empty()
        placeholder.markdown("*Typing...*")
        full_response = typing_effect(
            rag_pipeline.ask_groq_stream(
                user_query,
                st.session_state.doc_context,
                st.session_state.messages,
                st.session_state.image_b64 if has_image else None
            ),
            placeholder
        )

    st.session_state.messages.append({"role": "assistant", "content": full_response})
    sync_current_chat()
    st.rerun()
