import pypdf
import docx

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
