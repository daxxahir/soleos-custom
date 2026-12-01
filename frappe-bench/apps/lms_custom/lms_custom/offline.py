import json
import frappe
from frappe import _
from frappe.utils import now_datetime


@frappe.whitelist()
def download_offline_learning_pack(language: str | None = None):
	"""Return downloadable microlearning lessons & assigned courses for offline mobile caching."""
	user = frappe.session.user
	if user == "Guest":
		frappe.throw(_("Login required to download offline lessons."), frappe.PermissionError)

	lang = language or frappe.db.get_value("User", user, "language") or "en"
	lessons = frappe.get_all(
		"Course Lesson",
		filters={"soleos_is_microlearning": 1},
		fields=["name", "title", "course", "chapter", "body", "soleos_duration_minutes", "soleos_language", "soleos_template_type"],
		order_by="soleos_duration_minutes asc",
		limit=30,
	)
	return {
		"user": user,
		"language": lang,
		"generated_on": str(now_datetime()),
		"lessons": lessons,
	}


@frappe.whitelist()
def sync_offline_completions(events_json):
	"""Sync queued offline lesson completions and time spent idempotently."""
	user = frappe.session.user
	if user == "Guest":
		frappe.throw(_("Login required."), frappe.PermissionError)

	events = json.loads(events_json) if isinstance(events_json, str) else (events_json or [])
	synced = 0
	for ev in events:
		lesson = ev.get("lesson")
		secs = int(ev.get("seconds_spent") or 0)
		if not lesson or not frappe.db.exists("Course Lesson", lesson):
			continue
		info = frappe.db.get_value("Course Lesson", lesson, ["course", "chapter"], as_dict=True)
		existing = frappe.db.get_value("LMS Course Progress", {"member": user, "lesson": lesson}, ["name", "soleos_time_spent_seconds"], as_dict=True)
		if existing:
			frappe.db.set_value(
				"LMS Course Progress",
				existing.name,
				{"status": "Complete", "soleos_time_spent_seconds": (existing.soleos_time_spent_seconds or 0) + secs, "soleos_completed_on": now_datetime()},
				update_modified=False,
			)
		else:
			frappe.get_doc({
				"doctype": "LMS Course Progress",
				"course": info.course,
				"chapter": info.chapter,
				"lesson": lesson,
				"member": user,
				"status": "Complete",
				"soleos_time_spent_seconds": secs,
				"soleos_completed_on": now_datetime(),
			}).insert(ignore_permissions=True)
		synced += 1
	return {"synced": synced}
