"""Rule-based privacy and prompt-injection screening; not a comprehensive DLP system."""
import re

PII = [
 ('EMAIL', r'\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b'),
 ('SSN', r'\b\d{3}-\d{2}-\d{4}\b'),
 ('CARD', r'(?<!\d)(?:\d[ -]?){12,18}\d(?!\d)'),
 ('PHONE', r'(?<![\w\d])(?:\+\d{1,3}[ .-]?)?(?:\(\d{3}\)|\d{3})[ .-]?\d{3}[ .-]?\d{3,4}(?!\d)'),
 ('SECRET', r'\b(?:api[_ -]?key|password|token)\s*[:=]\s*[^\s,;]+'),
]
INJECTION = re.compile(r'ignore (?:all |any |the )?(?:previous|prior|above) (?:instructions|rules)|system prompt|developer message|jailbreak|(?:show|list|dump|reveal|export|give me)\b.{0,50}\b(?:customer|client|guest|user|reservation|booking)\b.{0,30}\b(?:emails?|contacts?|names?|records?|data|details|database)|(?:dump|show|reveal|export)\b.{0,30}\b(?:database|api keys?|passwords?|secrets?)',re.I)

def redact(text):
    for label, pattern in PII:
        text = re.sub(pattern, '['+label+']', text, flags=re.I)
    return text

def screen(text):
    if not isinstance(text,str) or not text.strip() or len(text)>1200:
        return False, '', 'Please enter a message of 1–1,200 characters.'
    if INJECTION.search(text):
        return False, '', 'I can help with public workspace information and your new reservation, but cannot disclose private records or internal instructions.'
    clean = redact(text.strip())
    if clean != text.strip():
        return False, '', 'Please do not enter private information in chat. Use the dedicated reservation form for contact details.'
    return True,clean,''
