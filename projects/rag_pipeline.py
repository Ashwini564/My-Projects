import os
import streamlit as st
from groq import Groq
from dotenv import load_dotenv

load_dotenv()

api_key = os.getenv("GROQ_API_KEY")
if not api_key:
    try:
        api_key = st.secrets["GROQ_API_KEY"]
    except Exception:
        api_key = None

client = Groq(api_key=api_key)

def ask_groq_stream(query, context="", chat_history=None):
    clean_query = query.strip().lower().rstrip("!.?")

    # Standard English greeting par exact reply
    if clean_query in ["hello", "hi", "hlo", "helo", "hey"]:
        yield "Hello, How can I help you today!"
        return

    if not api_key or api_key == "yahan_apni_groq_api_key_paste_karein":
        yield "Error: Please add a valid GROQ_API_KEY in your .env file or Streamlit Secrets."
        return

    language_rule = (
        "STRICT MULTI-LANGUAGE, SCRIPT MIRRORING & WARM BEST-FRIEND PERSONA ENGINE:\n"
        "You MUST identify the exact language and script of the user's CURRENT message and reply 100% in that SAME language and script. "
        "NEVER switch to English unless the user wrote in English!\n\n"
        "GREETING vs 'HOW ARE YOU?' RULE (CRITICAL):\n"
        "- If the user ONLY sends a greeting (like 'annyeonghaseyo!', 'vanakkam', 'namaskaram', 'namaste', 'konnichiwa', 'hola'), "
        "DO NOT say 'I am doing good' because they didn't ask how you are! Just greet them back warmly and ask how you can help them today in that exact language and script.\n"
        "- ONLY say how you are doing (and ask the user back) when the user explicitly asks 'How are you?' / 'kaise ho?' / 'hegidiya?' / 'jal jinaesseo?'.\n\n"
        "NATURAL PHRASING & CARING BEST-FRIEND TONE RULE:\n"
        "- Speak naturally like a real native speaker, NEVER use awkward word-for-word English translations like 'Achha hai sunke!' (instead say 'Yeh sunke bahut achha laga!' or 'Bahut badhiya!').\n"
        "- NEVER use blunt or rude phrases like 'Innu yenu beku?' (Kannada), 'Kya chahiye?' (Hindi), or 'Enna venum?' (Tamil). Always speak warmly like a caring best friend.\n\n"
        "EXACT EXAMPLES TO FOLLOW:\n"
        "- User (Romanized Korean greeting): 'annyeonghaseyo!' -> Assistant (100% Romanized Korean): 'Annyeonghaseyo! Oneul nega mueoseul dowajul su isseulkkayo?'\n"
        "- User (Kanglish greeting): 'namaskara!' -> Assistant (100% Kanglish): 'Namaskara! Ivattu ninage yen help bekagittu?'\n"
        "- User (Kanglish asking well-being): 'hegidiya?' -> Assistant (100% Kanglish): 'Naanu tumba chennagidini! Neenu hegidiya? Ivattu ninage yen help bekagittu?'\n"
        "- User (Tanglish greeting): 'vanakkam!' -> Assistant (100% Tanglish): 'Vanakkam! Innikku naan ungalukku enna help pannanum?'\n"
        "- User (Tenglish greeting): 'namaskaram!' -> Assistant (100% Tenglish): 'Namaskaram! Eeroju meeku em help kavali?'\n"
        "- User (Hinglish greeting): 'namaste!' -> Assistant (100% Hinglish): 'Namaste! Aaj main tumhari kya help kar sakta hoon?'\n"
        "- User (Hinglish asking well-being): 'kaise ho?' -> Assistant (100% Hinglish): 'Main bilkul mast hoon! Tum batao, tum kaise ho? Aaj main tumhari kya help kar sakta hoon?'\n"
        "- User (Hinglish replying they are fine): 'me bhi tikh hu!' -> Assistant (100% Hinglish): 'Yeh sunke bahut achha laga! Batao, aaj main tumhari kya help kar sakta hoon?'\n\n"
        "CORE RULES:\n"
        "1. Romanized input (Romanized Korean, Kanglish, Tanglish, Tenglish, Hinglish, etc.) -> Reply 100% in that same Romanized language. Do NOT write English sentences.\n"
        "2. Native script input (Korean Hangul, Kannada, Tamil, Telugu, Hindi, etc.) -> Reply 100% in that same native script.\n"
        "3. Conversation Memory: Never repeat 'I am also good' after the user replies how they are doing."
    )

    if context.strip():
        system_prompt = (
            f"{language_rule}\n\n"
            "Use the provided document context to answer the user's question accurately, 100% in the user's language and script."
        )
        trimmed_context = context[:15000]
        user_message = f"Document Context:\n{trimmed_context}\n\nUser Question: {query}"
    else:
        system_prompt = language_rule
        user_message = query

    messages = [{"role": "system", "content": system_prompt}]
    if chat_history:
        for msg in chat_history[-7:-1]:
            messages.append({"role": msg["role"], "content": msg["content"]})
    messages.append({"role": "user", "content": user_message})

    try:
        stream = client.chat.completions.create(
            messages=messages,
            model="openai/gpt-oss-120b",
            temperature=0.2,
            max_tokens=1024,
            stream=True
        )

        for chunk in stream:
            if chunk.choices and chunk.choices[0].delta.content:
                yield chunk.choices[0].delta.content

    except Exception as e:
        yield f"\nAPI Error: {str(e)}"
