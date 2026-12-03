import io
import json
import uuid
import urllib.parse
import importlib
import streamlit as st
import streamlit.components.v1 as components
import rag_pipeline
from document_processor import extract_text_from_file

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

if "edit_index" not in st.session_state:
    st.session_state.edit_index = None

if "quick_prompt" not in st.session_state:
    st.session_state.quick_prompt = None

if "feedback" not in st.session_state:
    st.session_state.feedback = {}

if "last_voice_id" not in st.session_state:
    st.session_state.last_voice_id = ""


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


voice_text = st.query_params.get("voice_q", "")
voice_id = st.query_params.get("voice_id", "")
if voice_text and voice_id != st.session_state.last_voice_id:
    st.session_state.last_voice_id = voice_id
    st.session_state.quick_prompt = voice_text
    if "voice_q" in st.query_params:
        del st.query_params["voice_q"]
    if "voice_id" in st.query_params:
        del st.query_params["voice_id"]

# Top Header + Right Side Temporary Chat Checkbox
head_col, temp_col = st.columns([7.8, 2.2])
with head_col:
    st.title("Hello, How can I help you!")
    st.caption("Upload your documents (PDF, DOCX, TXT) or chat via text or voice in any language!")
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
                    st.markdown(msg["content"])
                with col_copy:
                    if st.button("📋 Copy", key=f"copy_{idx}", help="Copy message"):
                        st.toast("Copied!")
                        st.code(msg["content"], language=None)
                with col_edit:
                    if st.button("✏️ Edit", key=f"edit_{idx}", help="Edit message"):
                        st.session_state.edit_index = idx
                        st.rerun()
        else:
            col_msg, col_copy, col_like, col_dislike = st.columns([7.5, 1, 0.75, 0.75])
            with col_msg:
                st.markdown(msg["content"])
            with col_copy:
                if st.button("📋 Copy", key=f"copy_ai_{idx}", help="Copy reply"):
                    st.toast("Reply copied!")
                    st.code(msg["content"], language=None)
            with col_like:
                current_fb = st.session_state.feedback.get(idx)
                like_label = "👍 Liked" if current_fb == "like" else "👍"
                if st.button(like_label, key=f"like_{idx}", help="Like reply"):
                    st.session_state.feedback[idx] = "like"
                    st.toast("Thanks for your feedback! 👍")
                    st.rerun()
            with col_dislike:
                current_fb = st.session_state.feedback.get(idx)
                dislike_label = "👎 Disliked" if current_fb == "dislike" else "👎"
                if st.button(dislike_label, key=f"dislike_{idx}", help="Dislike reply"):
                    st.session_state.feedback[idx] = "dislike"
                    st.toast("Feedback noted! We'll improve. 👎")
                    st.rerun()

if st.session_state.get("regenerate", False):
    st.session_state.regenerate = False
    last_user_msg = st.session_state.messages[-1]["content"]
    with st.chat_message("assistant"):
        placeholder = st.empty()
        placeholder.markdown("*Typing...*")
        full_response = ""
        for chunk in rag_pipeline.ask_groq_stream(
            last_user_msg,
            st.session_state.doc_context,
            st.session_state.messages
        ):
            full_response += chunk
            placeholder.markdown(full_response + "▌")
        placeholder.markdown(full_response)
    st.session_state.messages.append({"role": "assistant", "content": full_response})
    sync_current_chat()
    st.rerun()

user_query = st.chat_input("Type your message here...")

components.html(
    """
    <script>
    const doc = window.parent.document;

    const micSVG = `
    <svg width="20" height="20" viewBox="0 0 24 24" fill="currentColor" xmlns="http://w3.org">
        <path d="M12 14C13.66 14 15 12.66 15 11V5C15 3.34 13.66 2 12 2C10.34 2 9 3.34 9 5V11C9 12.66 10.34 14 12 14Z"/>
        <path d="M17 11C17 13.76 14.76 16 12 16C9.24 16 7 13.76 7 11H5C5 14.53 7.61 17.43 11 17.92V21H13V17.92C16.39 17.43 19 14.53 19 11H17Z"/>
    </svg>`;

    function injectMicButton() {
        const chatInput = doc.querySelector('[data-testid="stChatInput"]');
        if (!chatInput || doc.getElementById("inline-mic-btn")) return;

        const textArea = chatInput.querySelector("textarea");
        if (textArea) {
            textArea.style.paddingRight = "80px";
        }

        const micBtn = doc.createElement("button");
        micBtn.id = "inline-mic-btn";
        micBtn.type = "button";
        micBtn.title = "Voice Typing";
        micBtn.innerHTML = micSVG;
        Object.assign(micBtn.style, {
            position: "absolute",
            right: "46px",
            bottom: "8px",
            zIndex: "999",
            background: "transparent",
            border: "none",
            color: "#d1d5db",
            cursor: "pointer",
            padding: "5px",
            borderRadius: "50%",
            display: "flex",
            alignItems: "center",
            justifyContent: "center"
        });

        micBtn.onclick = function(e) {
            e.preventDefault();
            e.stopPropagation();
            const SpeechRecognition = window.parent.SpeechRecognition || window.parent.webkitSpeechRecognition;
            if (!SpeechRecognition) {
                alert("Voice typing works in Chrome, Edge, or Safari.");
                return;
            }
            const recognition = new SpeechRecognition();
            recognition.lang = "en-IN";
            recognition.interimResults = false;

            recognition.onstart = function() {
                micBtn.style.color = "#ff4b4b";
                if (textArea) textArea.placeholder = "Listening... speak now";
            };

            recognition.onresult = function(event) {
                const transcript = event.results[0][0].transcript;
                const url = new URL(window.parent.location.href);
                url.searchParams.set("voice_q", transcript);
                url.searchParams.set("voice_id", Date.now().toString());
                window.parent.location.href = url.toString();
            };

            recognition.onerror = function() {
                micBtn.style.color = "#d1d5db";
                if (textArea) textArea.placeholder = "Type your message here...";
            };

            recognition.onend = function() {
                micBtn.style.color = "#d1d5db";
                if (textArea) textArea.placeholder = "Type your message here...";
            };

            recognition.start();
        };

        const wrapper = chatInput.querySelector("div");
        if (wrapper) {
            wrapper.style.position = "relative";
            wrapper.appendChild(micBtn);
        }
    }

    setTimeout(injectMicButton, 300);
    </script>
    """,
    height=0
)

if st.session_state.quick_prompt:
    user_query = st.session_state.quick_prompt
    st.session_state.quick_prompt = None

if user_query:
    st.session_state.messages.append({"role": "user", "content": user_query})
    sync_current_chat()
    with st.chat_message("user"):
        col_msg, col_copy, col_edit = st.columns([8, 1, 1])
        with col_msg:
            st.markdown(user_query)
        with col_copy:
            st.button("📋 Copy", key=f"copy_new_{len(st.session_state.messages)}")
        with col_edit:
            st.button("✏️ Edit", key=f"edit_new_{len(st.session_state.messages)}")

    with st.chat_message("assistant"):
        placeholder = st.empty()
        placeholder.markdown("*Typing...*")

        full_response = ""
        for chunk in rag_pipeline.ask_groq_stream(
            user_query,
            st.session_state.doc_context,
            st.session_state.messages
        ):
            full_response += chunk
            placeholder.markdown(full_response + "▌")

        placeholder.markdown(full_response)

    st.session_state.messages.append({"role": "assistant", "content": full_response})
    sync_current_chat()
    st.rerun()
  
