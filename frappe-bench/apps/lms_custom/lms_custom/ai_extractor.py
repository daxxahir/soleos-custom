import os
import frappe
from frappe import _

SUPPORTED_EXTENSIONS = {".txt", ".md", ".csv", ".html", ".htm", ".pdf", ".xlsx"}
MAX_FILE_BYTES = 10 * 1024 * 1024  # 10 MB


def resolve_file_path(file_url: str) -> str:
	"""Resolve a Frappe File URL (/files/... or /private/files/...) to an absolute path on disk."""
	if not file_url:
		frappe.throw(_("No source file provided."))

	if file_url.startswith("/private/files/"):
		rel = file_url[len("/private/files/"):]
		path = frappe.get_site_path("private", "files", rel)
	elif file_url.startswith("/files/"):
		rel = file_url[len("/files/"):]
		path = frappe.get_site_path("public", "files", rel)
	else:
		frappe.throw(_("Unsupported file location: {0}").format(file_url))

	if not os.path.isfile(path):
		frappe.throw(_("Source file not found on server: {0}").format(file_url))
	return path


def extract_text_from_file(file_url: str, max_chars: int = 24000) -> dict:
	"""Validate and extract plain text from a supported source document."""
	path = resolve_file_path(file_url)
	ext = os.path.splitext(path)[1].lower()
	if ext not in SUPPORTED_EXTENSIONS:
		frappe.throw(
			_("Unsupported file format '{0}'. Supported formats: {1}").format(
				ext or "unknown", ", ".join(sorted(SUPPORTED_EXTENSIONS))
			)
		)

	size = os.path.getsize(path)
	if size == 0:
		frappe.throw(_("Uploaded source file is empty."))
	if size > MAX_FILE_BYTES:
		frappe.throw(_("Source file exceeds maximum allowed size of 10 MB."))

	try:
		if ext in {".txt", ".md", ".csv"}:
			with open(path, "r", encoding="utf-8", errors="replace") as f:
				text = f.read()
		elif ext in {".html", ".htm"}:
			from bs4 import BeautifulSoup
			with open(path, "r", encoding="utf-8", errors="replace") as f:
				soup = BeautifulSoup(f.read(), "html.parser")
			text = soup.get_text(separator="\n", strip=True)
		elif ext == ".pdf":
			from pypdf import PdfReader
			reader = PdfReader(path)
			pages = [(p.extract_text() or "").strip() for p in reader.pages]
			text = "\n\n".join(p for p in pages if p)
		elif ext == ".xlsx":
			import openpyxl
			wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
			rows_out = []
			for sheet in wb.worksheets:
				rows_out.append(f"## {sheet.title}")
				for row in sheet.iter_rows(values_only=True):
					vals = [str(c).strip() for c in row if c is not None and str(c).strip()]
					if vals:
						rows_out.append(" | ".join(vals))
			text = "\n".join(rows_out)
		else:
			frappe.throw(_("Unsupported file format: {0}").format(ext))
	except frappe.ValidationError:
		raise
	except Exception as exc:
		frappe.log_error(frappe.get_traceback(), "Soleos AI: Source Extraction Failed")
		frappe.throw(_("Failed to extract text from {0}: {1}").format(ext, str(exc)))

	cleaned = (text or "").strip()
	if not cleaned:
		frappe.throw(_("No readable text could be extracted from the source document."))

	if max_chars and len(cleaned) > max_chars:
		cleaned = cleaned[:max_chars]

	return {"text": cleaned, "format": ext.lstrip(".")}
