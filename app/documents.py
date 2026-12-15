"""Turn an uploaded brief (.pdf, .docx or .txt) into plain text. Nothing is stored."""
import base64
import binascii
import re
import time
import zipfile
from io import BytesIO
from xml.etree import ElementTree

from pypdf import PdfReader
from pypdf.errors import PyPdfError

from app.models import MAX_BRIEF_CHARS, ExtractedText, UploadRequest

MAX_BYTES = 3 * 1024 * 1024
MAX_PAGES = 150
MAX_XML_BYTES = 25 * 1024 * 1024
PDF_SECONDS = 12  # a crafted PDF can take seconds a page: stop reading rather than tie up the server
MAX_PAGE_CONTENT = 2 * 1024 * 1024  # bytes of drawing instructions in one page; text pages use far less
MAX_PDF_CONTENT = 16 * 1024 * 1024
W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'


class DocumentError(ValueError):
    pass


def word_paragraphs(xml: bytes) -> list[str]:
    root = ElementTree.fromstring(xml)
    paragraphs = []
    for paragraph in root.iter(W + 'p'):
        parts = []
        for node in paragraph.iter():
            if node.tag == W + 't' and node.text:
                parts.append(node.text)
            elif node.tag == W + 'tab':
                parts.append('\t')
            elif node.tag in (W + 'br', W + 'cr'):
                parts.append('\n')
        line = ''.join(parts).strip()
        if line:
            paragraphs.append(line)
    return paragraphs


def from_docx(data: bytes) -> tuple[str, list[str]]:
    try:
        archive = zipfile.ZipFile(BytesIO(data))
    except (zipfile.BadZipFile, OSError, EOFError, ValueError):
        raise DocumentError('This .docx file is damaged or is not a Word document.') from None
    with archive:
        names = set(archive.namelist())
        if 'word/document.xml' not in names:
            raise DocumentError('This .docx file has no document body.')
        if sum(info.file_size for info in archive.infolist()) > MAX_XML_BYTES:
            raise DocumentError('This .docx file expands to more than 25 MB.')
        try:
            body = word_paragraphs(archive.read('word/document.xml'))
            notes = []
            for part, label in (('word/footnotes.xml', 'Footnotes'), ('word/endnotes.xml', 'Endnotes')):
                if part in names:
                    found = word_paragraphs(archive.read(part))
                    if found:
                        notes.append(label + '\n\n' + '\n\n'.join(found))
        except (ElementTree.ParseError, zipfile.BadZipFile, RuntimeError, NotImplementedError, OSError, EOFError,
                ValueError, KeyError):
            # Damaged entries, encrypted entries, unknown compression, entity tricks: all just unreadable.
            raise DocumentError('This .docx file is damaged, encrypted or could not be read.') from None
    warnings = ['Footnotes and endnotes are added after the body text.'] if notes else []
    return '\n\n'.join([*body, *notes]), warnings


def from_pdf(data: bytes) -> tuple[str, int, list[str]]:
    started, texts, budget, stopped = time.monotonic(), [], MAX_PDF_CONTENT, ''
    try:
        reader = PdfReader(BytesIO(data))
        if reader.is_encrypted and not reader.decrypt(''):
            raise DocumentError('This PDF is password-protected. Remove the password, or paste the text.')
        pages = reader.pages
        for page in list(pages)[:MAX_PAGES]:
            if time.monotonic() - started > PDF_SECONDS:
                stopped = 'Reading this PDF took too long, so only its first pages were read.'
                break
            contents = page.get_contents()
            size = len(contents.get_data()) if contents is not None else 0
            budget -= size
            if size > MAX_PAGE_CONTENT or budget < 0:
                stopped = 'This PDF has unusually heavy pages, so only its first pages were read.'
                break
            texts.append((page.extract_text() or '').strip())
            if sum(len(text) for text in texts) > MAX_BRIEF_CHARS:
                break  # everything after this would be cut anyway
    except DocumentError:
        raise
    except (PyPdfError, ValueError, KeyError, TypeError, AttributeError, IndexError, RecursionError, OSError,
            NotImplementedError, ZeroDivisionError):
        raise DocumentError('This PDF is damaged or could not be read.') from None
    warnings = [stopped] if stopped else []
    if len(pages) > MAX_PAGES:
        warnings.append(f'Only the first {MAX_PAGES} pages were read.')
    text = '\n\n'.join(text for text in texts if text)
    # Rejoin words that the PDF hyphenated across lines.
    text = re.sub(r'(\w)-\n(\w)', r'\1\2', text)
    if not text.strip() and stopped:
        raise DocumentError('This PDF could not be read in reasonable time. Paste the text instead.')
    if not text.strip():
        raise DocumentError('This PDF has no text layer (it looks scanned). Run OCR on it first, or paste the text.')
    return text, len(pages), warnings


def extract(upload: UploadRequest) -> ExtractedText:
    name = upload.filename.rsplit('/', 1)[-1].rsplit('\\', 1)[-1]
    kind = name.lower().rsplit('.', 1)[-1] if '.' in name else ''
    if kind not in ('pdf', 'docx', 'txt'):
        raise DocumentError('Upload a .pdf, .docx or .txt file. Older .doc files: save as .docx first.')
    try:
        data = base64.b64decode(upload.content_base64, validate=True)
    except (binascii.Error, ValueError):
        raise DocumentError('The upload was not valid base64.') from None
    if len(data) > MAX_BYTES:
        raise DocumentError('Files can be up to 3 MB.')
    pages = None
    if kind == 'pdf':
        if not data.startswith(b'%PDF'):
            raise DocumentError('This file is not a PDF.')
        text, pages, warnings = from_pdf(data)
    elif kind == 'docx':
        text, warnings = from_docx(data)
    else:
        text, warnings = data.decode('utf-8', errors='replace'), []
    text = text.replace('\r\n', '\n').replace('\x00', '').strip()
    if not text:
        raise DocumentError('No text found in this file.')
    truncated = len(text) > MAX_BRIEF_CHARS
    if truncated:
        warnings.append(f'Only the first {MAX_BRIEF_CHARS:,} characters (about 50 pages) can be checked at once.')
    return ExtractedText(filename=name, text=text[:MAX_BRIEF_CHARS], pages=pages, truncated=truncated, warnings=warnings)
