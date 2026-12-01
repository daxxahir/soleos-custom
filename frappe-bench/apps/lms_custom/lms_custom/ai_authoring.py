import json
import frappe
from frappe import _
from frappe.utils import now_datetime

from lms_custom.ai_extractor import extract_text_from_file
from lms_custom.ai_service import generate_structured_training_content
from lms_custom.authoring import (
	AUTHOR_ROLES,
	REVIEWER_ROLES,
	_require_author_role,
	_require_reviewer_role,
	publish_draft_to_lesson,
)


@frappe.whitelist()
def create_ai_draft(source_file: str | None = None, source_text: str | None = None, course: str | None = None, chapter: str | None = None):
	_require_author_role()
	if not source_file and not (source_text or "").strip():
		frappe.throw(_("Please provide a source document or source text."))

	doc = frappe.get_doc({
		"doctype": "Soleos AI Content Draft",
		"author": frappe.session.user,
		"source_file": source_file or "",
		"source_text": source_text or "",
		"course": course or "",
		"chapter": chapter or "",
		"status": "Draft",
		"extraction_status": "Extracted" if (source_text or "").strip() and not source_file else "Pending",
		"generation_status": "Pending",
	})
	doc.insert(ignore_permissions=True)
	return doc.name


@frappe.whitelist()
def extract_source_for_ai_draft(draft_name: str):
	_require_author_role()
	doc = frappe.get_doc("Soleos AI Content Draft", draft_name)
	doc.check_permission("write")

	try:
		settings = frappe.get_single("Soleos AI Settings")
		max_chars = int(settings.max_source_chars or 24000)
		extracted = extract_text_from_file(doc.source_file, max_chars=max_chars)
		doc.source_text = extracted["text"]
		doc.source_format = extracted["format"]
		doc.extraction_status = "Extracted"
		doc.error_message = ""
		doc.save(ignore_permissions=True)
		return {"name": doc.name, "format": doc.source_format, "chars": len(doc.source_text)}
	except Exception as exc:
		doc.extraction_status = "Failed"
		doc.error_message = str(exc)[:250]
		doc.save(ignore_permissions=True)
		raise


@frappe.whitelist()
def generate_ai_draft_content(draft_name: str):
	"""Generate structured lesson & quiz draft using configured AI provider. Never auto-publishes."""
	_require_author_role()
	doc = frappe.get_doc("Soleos AI Content Draft", draft_name)
	doc.check_permission("write")

	if doc.source_file and doc.extraction_status != "Extracted":
		extract_source_for_ai_draft(doc.name)
		doc.reload()

	try:
		result = generate_structured_training_content(doc.source_text)
		meta = result.pop("_metadata", {})
		doc.lesson_title = result["lesson_title"]
		doc.learning_objectives = "\n".join(f"- {o}" for o in result["learning_objectives"])
		doc.lesson_summary = result["lesson_summary"]
		doc.lesson_content = result["lesson_content"]
		doc.suggested_activities = "\n".join(f"- {a}" for a in result["suggested_activities"])
		doc.quiz_title = result["quiz_title"]
		doc.quiz_questions_json = json.dumps(result["quiz_questions"], indent=2)
		doc.ai_provider = meta.get("provider", "")
		doc.ai_model = meta.get("model", "")
		doc.generation_status = "Generated"
		doc.generated_on = now_datetime()
		doc.error_message = ""
		doc.status = "Generated"
		doc.save(ignore_permissions=True)
		return {
			"name": doc.name,
			"status": doc.status,
			"lesson_title": doc.lesson_title,
			"quiz_title": doc.quiz_title,
			"question_count": len(result["quiz_questions"]),
		}
	except Exception as exc:
		doc.generation_status = "Failed"
		doc.error_message = str(exc)[:250]
		doc.save(ignore_permissions=True)
		raise


@frappe.whitelist()
def edit_ai_draft(
	draft_name: str,
	lesson_title: str | None = None,
	learning_objectives: str | None = None,
	lesson_summary: str | None = None,
	lesson_content: str | None = None,
	suggested_activities: str | None = None,
	quiz_title: str | None = None,
	quiz_questions_json: str | None = None,
):
	_require_author_role()
	doc = frappe.get_doc("Soleos AI Content Draft", draft_name)
	doc.check_permission("write")

	for field, val in (
		("lesson_title", lesson_title),
		("learning_objectives", learning_objectives),
		("lesson_summary", lesson_summary),
		("lesson_content", lesson_content),
		("suggested_activities", suggested_activities),
		("quiz_title", quiz_title),
		("quiz_questions_json", quiz_questions_json),
	):
		if val is not None:
			setattr(doc, field, val)

	doc.save(ignore_permissions=True)
	return {"name": doc.name, "status": doc.status}


@frappe.whitelist()
def submit_ai_draft_for_review(draft_name: str):
	_require_author_role()
	doc = frappe.get_doc("Soleos AI Content Draft", draft_name)
	doc.check_permission("write")
	if not (doc.lesson_title or "").strip() or not (doc.lesson_content or "").strip():
		frappe.throw(_("Lesson Title and Lesson Content are required before submitting for review."))
	doc.status = "Under Review"
	doc.save(ignore_permissions=True)
	return {"name": doc.name, "status": doc.status}


@frappe.whitelist()
def approve_ai_draft(draft_name: str, decision: str, notes: str | None = None):
	_require_reviewer_role()
	if decision not in ("Approved", "Rejected"):
		frappe.throw(_("Decision must be 'Approved' or 'Rejected'."))
	doc = frappe.get_doc("Soleos AI Content Draft", draft_name)
	doc.status = decision
	doc.reviewer = frappe.session.user
	if notes is not None:
		doc.review_notes = notes
	doc.save(ignore_permissions=True)
	return {"name": doc.name, "status": doc.status, "reviewer": doc.reviewer}


@frappe.whitelist()
def publish_ai_draft(draft_name: str):
	"""Publish an Approved AI Content Draft through the existing LMS authoring & lesson workflow."""
	_require_author_role()
	doc = frappe.get_doc("Soleos AI Content Draft", draft_name)
	doc.check_permission("write")

	if doc.status != "Approved":
		frappe.throw(_("AI-generated content must be Approved before publishing."))
	if not doc.course or not doc.chapter:
		frappe.throw(_("Target LMS Course and Course Chapter are required before publishing."))

	quiz_name = doc.published_quiz
	questions = json.loads(doc.quiz_questions_json or "[]")
	if questions and not quiz_name:
		quiz_doc = frappe.get_doc({
			"doctype": "LMS Quiz",
			"title": doc.quiz_title or f"{doc.lesson_title} Quiz",
			"passing_percentage": 50,
			"show_answers": 1,
		})
		for q in questions:
			q_payload = {
				"doctype": "LMS Question",
				"question": q["question"],
				"type": "Choices",
			}
			for i, opt in enumerate(q.get("options", [])[:4], start=1):
				q_payload[f"option_{i}"] = opt["text"]
				q_payload[f"is_correct_{i}"] = 1 if opt.get("is_correct") else 0
				if q.get("explanation"):
					q_payload[f"explanation_{i}"] = q["explanation"]
			q_rec = frappe.get_doc(q_payload).insert(ignore_permissions=True)
			quiz_doc.append("questions", {"question": q_rec.name, "marks": 1})
		quiz_doc.insert(ignore_permissions=True)
		quiz_name = quiz_doc.name

	content_draft = frappe.get_doc({
		"doctype": "Soleos Content Draft",
		"title": doc.lesson_title,
		"course": doc.course,
		"chapter": doc.chapter,
		"author": doc.author,
		"status": "Approved",
		"reviewer": doc.reviewer,
		"blocks": [
			{"block_type": "Text", "heading": "Learning Objectives", "body": doc.learning_objectives or ""},
			{"block_type": "Text", "heading": "Summary", "body": doc.lesson_summary or ""},
			{"block_type": "Text", "heading": "Lesson Content", "body": doc.lesson_content or ""},
			{"block_type": "Activity", "heading": "Suggested Activities", "body": doc.suggested_activities or ""},
			*([{"block_type": "Quiz Link", "heading": "Knowledge Check", "quiz": quiz_name}] if quiz_name else []),
		],
	}).insert(ignore_permissions=True)

	pub_res = publish_draft_to_lesson(content_draft.name)
	doc.published_content_draft = content_draft.name
	doc.published_lesson = pub_res["lesson"]
	doc.published_quiz = quiz_name or ""
	doc.status = "Published"
	doc.save(ignore_permissions=True)
	return {
		"name": doc.name,
		"status": doc.status,
		"content_draft": content_draft.name,
		"lesson": pub_res["lesson"],
		"quiz": quiz_name,
	}
