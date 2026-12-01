import frappe
from frappe import _
from frappe.utils import now_datetime


@frappe.whitelist()
def get_microlearning_catalogue(
	max_minutes: int | None = None,
	tag: str | None = None,
	template_type: str | None = None,
	language: str | None = None,
	course: str | None = None,
):
	"""Return microlearning lessons filtered by duration, tag, template type, language, and course."""
	filters = {"soleos_is_microlearning": 1}
	if max_minutes is not None and str(max_minutes).strip() != "":
		filters["soleos_duration_minutes"] = ["<=", int(max_minutes)]
	if template_type:
		filters["soleos_template_type"] = template_type
	if language:
		filters["soleos_language"] = language
	if course:
		filters["course"] = course

	lessons = frappe.get_all(
		"Course Lesson",
		filters=filters,
		fields=[
			"name",
			"title",
			"course",
			"chapter",
			"soleos_duration_minutes",
			"soleos_microlearning_tags",
			"soleos_template_type",
			"soleos_language",
		],
		order_by="soleos_duration_minutes asc, title asc",
	)

	if tag:
		tag_lower = tag.strip().lower()
		lessons = [
			l for l in lessons
			if tag_lower in (l.get("soleos_microlearning_tags") or "").lower()
		]

	user = frappe.session.user
	if lessons and user != "Guest":
		lesson_names = [l["name"] for l in lessons]
		progress_rows = frappe.get_all(
			"LMS Course Progress",
			filters={"member": user, "lesson": ["in", lesson_names]},
			fields=["lesson", "status", "soleos_time_spent_seconds"],
		)
		prog_map = {p["lesson"]: p for p in progress_rows}
		for l in lessons:
			p = prog_map.get(l["name"], {})
			l["progress_status"] = p.get("status", "Incomplete")
			l["time_spent_seconds"] = p.get("soleos_time_spent_seconds", 0)

	return lessons


@frappe.whitelist()
def track_lesson_duration(lesson: str, seconds_spent: int):
	"""Accumulate time spent on a Course Lesson in LMS Course Progress."""
	user = frappe.session.user
	if user == "Guest":
		frappe.throw(_("Login required to track lesson duration."), frappe.PermissionError)

	seconds = max(0, int(seconds_spent or 0))
	lesson_info = frappe.db.get_value("Course Lesson", lesson, ["course", "chapter"], as_dict=True)
	if not lesson_info:
		frappe.throw(_("Course Lesson {0} not found.").format(lesson))

	existing = frappe.db.get_value(
		"LMS Course Progress",
		{"member": user, "lesson": lesson},
		["name", "soleos_time_spent_seconds", "status"],
		as_dict=True,
	)
	if existing:
		total = (existing.soleos_time_spent_seconds or 0) + seconds
		updates = {"soleos_time_spent_seconds": total}
		if existing.status == "Complete":
			updates["soleos_completed_on"] = now_datetime()
		frappe.db.set_value("LMS Course Progress", existing.name, updates, update_modified=False)
		return {"progress": existing.name, "time_spent_seconds": total}

	doc = frappe.get_doc({
		"doctype": "LMS Course Progress",
		"course": lesson_info.course,
		"chapter": lesson_info.chapter,
		"lesson": lesson,
		"member": user,
		"status": "Partially Complete",
		"soleos_time_spent_seconds": seconds,
	})
	doc.insert(ignore_permissions=True)
	return {"progress": doc.name, "time_spent_seconds": seconds}


@frappe.whitelist()
def get_localized_course_content(course: str, language: str | None = None):
	"""Return localized course & lessons for the requested (or user's) language with fallback to base course."""
	lang = language or frappe.db.get_value("User", frappe.session.user, "language") or "en"
	target_course = frappe.db.get_value(
		"LMS Course",
		{"soleos_parent_course": course, "soleos_language": lang, "published": 1},
		"name",
	)
	resolved_course = target_course or course
	course_doc = frappe.db.get_value(
		"LMS Course",
		resolved_course,
		["name", "title", "short_introduction", "soleos_language", "soleos_estimated_minutes"],
		as_dict=True,
	)
	if not course_doc:
		frappe.throw(_("Course {0} not found.").format(course))

	base_lessons = frappe.get_all(
		"Course Lesson",
		filters={"course": resolved_course},
		fields=["name", "title", "chapter", "soleos_duration_minutes", "soleos_language", "soleos_is_microlearning"],
		order_by="creation asc",
	)
	localized_lessons = []
	for lesson in base_lessons:
		variant = frappe.db.get_value(
			"Course Lesson",
			{"soleos_parent_lesson": lesson["name"], "soleos_language": lang},
			["name", "title", "chapter", "soleos_duration_minutes", "soleos_language", "soleos_is_microlearning"],
			as_dict=True,
		)
		localized_lessons.append(variant or lesson)

	return {
		"requested_course": course,
		"requested_language": lang,
		"resolved_course": course_doc,
		"fallback_used": not bool(target_course),
		"lessons": localized_lessons,
	}
