import base64
import io

import pypdf
import docx
from PIL import Image, ImageOps


def extract_text_from_file(uploaded_file):
    """
    Uploaded PDF, DOCX, ya TXT file se text extract karta hai.
    """
    text = ""
    file_name = uploaded_file.name.lower()

    try:
        if file_name.endswith(".pdf"):
            pdf_reader = pypdf.PdfReader(uploaded_file)
            for page in pdf_reader.pages:
                extracted = page.extract_text()
                if extracted:
                    text += extracted + "\n"

        elif file_name.endswith(".docx"):
            doc = docx.Document(uploaded_file)
            for para in doc.paragraphs:
                text += para.text + "\n"

        elif file_name.endswith(".txt"):
            text = uploaded_file.read().decode("utf-8")

    except Exception as e:
        return f"File padhne mein error aaya: {str(e)}"

    return text.strip()


def image_to_base64(file_bytes, max_side=1024):
    """
    Image ko chhota (resize) karke JPEG base64 text mein badalta hai.
    Isse Groq ko image bhejna fast aur safe hota hai (size limit ke andar).
    Error aaye to None return karta hai.
    """
    try:
        img = Image.open(io.BytesIO(file_bytes))
        img = ImageOps.exif_transpose(img)   # phone photos ko seedha karta hai
        img = img.convert("RGB")             # PNG transparency hatata hai
        img.thumbnail((max_side, max_side))  # badi image ko chhota karta hai
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=85)
        return base64.b64encode(buf.getvalue()).decode("utf-8")
    except Exception:
        return None
