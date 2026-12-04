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

TEXT_MODEL = "openai/gpt-oss-120b"
# Image samajhne wale (vision) models - text model image nahi padh sakta.
# Pehla model na mile to apne aap doosra try hoga.
VISION_MODELS = ["qwen/qwen3.8-27b", "qwen/qwen3.6-27b"]


def strip_think(chunks):
    """
    Kuch models <think>...</think> mein apni soch bhi bhejte hain.
    Yeh function wo hissa hata deta hai, sirf asli jawab dikhata hai.
    """
    buf = ""
    in_think = False
    for text in chunks:
        buf += text
        while True:
            if in_think:
                end = buf.find("</think>")
                if end == -1:
                    buf = buf[-8:]
                    break
                buf = buf[end + 8:]
                in_think = False
            else:
                start = buf.find("<think>")
                if start == -1:
                    safe = len(buf) - 6
                    if safe > 0:
                        yield buf[:safe]
                        buf = buf[safe:]
                    break
                if start > 0:
                    yield buf[:start]
                buf = buf[start + 7:]
                in_think = True
    if not in_think and buf:
        yield buf


def needs_image(query, prior_messages=None):
    """
    Check karta hai ki naye sawal ke liye attached image chahiye ya nahi.
    True  = sawal image ke baare mein hai (ya image wale jawab ka follow-up hai)
    False = sawal kisi aur topic ka hai, image bhejne ki zarurat nahi
    """
    if not api_key:
        return False

    recent = ""
    for m in (prior_messages or [])[-4:]:
        tag = " [image was used]" if m.get("has_image") else ""
        recent += f"{m['role']}{tag}: {str(m['content'])[:300]}\n"

    system = (
        "You are a router. The user has an image attached to the chat. "
        "Decide if the user's NEW question needs that image. "
        "Answer YES only if the question is about the attached image (describing it, reading text in it, "
        "asking about something shown in it, or a follow-up to an earlier answer that used the image). "
        "Answer NO if the question is about any other topic, is a general question, "
        "or asks you to create / draw / generate an image. "
        "Reply with exactly one word: YES or NO."
    )
    user = f"Recent chat:\n{recent or '(none)'}\n\nNew question: {query}\n\nDoes this question need the attached image?"

    try:
        res = client.chat.completions.create(
            model=TEXT_MODEL,
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
            temperature=0,
            max_tokens=400,
            reasoning_effort="low",
        )
        answer = (res.choices[0].message.content or "").strip().upper()
        if "YES" in answer:
            return True
        return False
    except Exception:
        # Router fail ho to purana behaviour (image bhej do) taaki image wala sawal na bigde
        return True


def ask_groq_stream(query, context="", chat_history=None, image_b64=None):
    clean_query = query.strip().lower().rstrip("!.?")

    # Standard English greeting par exact reply (image ke saath nahi)
    if not image_b64 and clean_query in ["hello", "hi", "hlo", "helo", "hey"]:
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
        "3. Conversation Memory: Never repeat 'I am also good' after the user replies how they are doing.\n\n"
        "IMAGE CREATION RULE (CRITICAL):\n"
        "- You can only UNDERSTAND images that the user uploads. You can NOT create, draw, design, generate or develop images, pictures, diagrams or sketches.\n"
        "- If the user asks you to create / draw / make / generate an image, picture, diagram or sketch "
        "(for example 'explain protocols with an image', 'image banao', 'draw a diagram'), reply in the user's language and script with this note: "
        "'Image development (image generation) feature abhi isme available nahi hai. Hum ise agle update mein add karenge!' "
        "Then offer to explain the topic in simple text, steps or a table instead. Do NOT describe any uploaded image in this case.\n"
        "- Uploading an image and asking about it is DIFFERENT from asking you to create an image. Never mix these two things up.\n\n"
        "MEDICAL RULE (CRITICAL - HIGHEST PRIORITY):\n"
        "- If the user asks anything about medical or health matters (diseases, symptoms, illness, injuries, medicines, tablets, doses, treatments, "
        "diagnosis, medical reports, medical images or scans, diet or exercise for a health condition, pregnancy, mental-health treatment, home remedies, etc.), "
        "you must NOT answer it, not even partly, and you must NOT give any tips or general information.\n"
        "- Instead reply ONLY with this note, written in the user's language and script: "
        "'Sorry, I can't answer this because AI can make mistakes. Please consult a qualified doctor.' "
        "(Hinglish example: 'Sorry, main iska jawab nahi de sakta kyunki AI galti kar sakta hai. Kripya kisi doctor se salah lein.')\n"
        "- This also applies when the question comes with an uploaded image or document, or is a follow-up of an earlier medical question. "
        "Never describe or analyse medical images or reports.\n"
        "- If the user says they are in an emergency or in danger (for example severe pain, poisoning, or thoughts of harming themselves), "
        "also tell them to call the local emergency number (112 in India) or go to the nearest hospital immediately.\n"
        "- Normal questions that only mention a medical word but do NOT ask for medical or health information "
        "(for example coding a hospital management system, or a grammar question) are allowed and must be answered normally."
    )

    if context.strip():
        system_prompt = (
            f"{language_rule}\n\n"
            "A document is provided as context. Use it ONLY if the user's question is about that document. "
            "If the question is about something else, ignore the document, answer the question normally, and do NOT mention the document. "
            "Always reply 100% in the user's language and script."
        )
        trimmed_context = context[:15000]
        user_text = f"Document Context:\n{trimmed_context}\n\nUser Question: {query}"
    else:
        system_prompt = language_rule
        user_text = query

    # Pichli chat / image / document ko kab use karna hai - yeh rule sab par lagta hai
    system_prompt += (
        "\n\nFOLLOW-UP vs NEW TOPIC RULE (CRITICAL):\n"
        "Look at the user's CURRENT question and decide:\n"
        "- FOLLOW-UP: the question refers to the earlier chat, the attached image or the document "
        "(for example 'isko explain karo', 'is image mein kya hai', 'aur batao', 'uska matlab', 'above', 'this', 'that'). "
        "In this case, use the earlier chat / image / document to answer.\n"
        "- NEW TOPIC: the question is about something different. In this case, treat it as a brand-new separate question. "
        "Answer it fresh and completely IGNORE the earlier chat, the attached image and the document. "
        "Do NOT mention them, do NOT describe the image, and do NOT say there is any confusion or mismatch.\n"
        "If you are not sure, assume it is a NEW TOPIC."
    )

    messages = [{"role": "system", "content": system_prompt}]
    if chat_history:
        for msg in chat_history[-7:-1]:
            messages.append({"role": msg["role"], "content": msg["content"]})

    # Image ho to message ko "text + image" format mein bhejte hain
    if image_b64:
        messages.append({
            "role": "user",
            "content": [
                {"type": "text", "text": user_text},
                {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{image_b64}"}},
            ],
        })
        models_to_try = VISION_MODELS
        extra = {}
    else:
        messages.append({"role": "user", "content": user_text})
        models_to_try = [TEXT_MODEL]
        # "low" reasoning = soch kam, jawab jaldi shuru -> typing effect turant dikhta hai
        extra = {"reasoning_effort": "low"}

    stream = None
    last_error = None
    for model_name in models_to_try:
        try:
            stream = client.chat.completions.create(
                messages=messages,
                model=model_name,
                temperature=0.2,
                max_tokens=4096,
                stream=True,
                **extra
            )
            break
        except Exception as e:
            last_error = e
            # Model nahi mila to agla model try karo, warna error dikhao
            if "model_not_found" in str(e) or "404" in str(e):
                continue
            yield f"\nAPI Error: {str(e)}"
            return

    if stream is None:
        yield f"\nAPI Error: {str(last_error)}"
        return

    try:
        cut_off = {"hit": False}

        def raw_chunks():
            for chunk in stream:
                if not chunk.choices:
                    continue
                if chunk.choices[0].finish_reason == "length":
                    cut_off["hit"] = True
                if chunk.choices[0].delta.content:
                    yield chunk.choices[0].delta.content

        for text in strip_think(raw_chunks()):
            yield text

        # Agar jawab limit ki wajah se beech mein ruka to user ko bata do
        if cut_off["hit"]:
            yield "\n\n*(Jawab bahut lamba tha isliye beech mein ruk gaya. Aage jaanne ke liye \"continue\" likho.)*"

    except Exception as e:
        yield f"\nAPI Error: {str(e)}"
