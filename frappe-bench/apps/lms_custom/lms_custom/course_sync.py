import frappe
from frappe.utils import today


def sync_to_lms_course(soleos_doc):
	"""Create or update the linked standard LMS Course from Soleos Course."""
	frappe.flags.in_soleos_course_sync = True
	try:
		if soleos_doc.lms_course and frappe.db.exists("LMS Course", soleos_doc.lms_course):
			lms_doc = frappe.get_doc("LMS Course", soleos_doc.lms_course)
		else:
			lms_doc = frappe.new_doc("LMS Course")
			lms_doc.append("instructors", {"instructor": frappe.session.user or "Administrator"})

		lms_doc.title = soleos_doc.title
		lms_doc.short_introduction = soleos_doc.short_introduction
		lms_doc.description = soleos_doc.description
		lms_doc.published = int(soleos_doc.published or 0)
		lms_doc.status = soleos_doc.status or "Approved"
		lms_doc.category = soleos_doc.category
		lms_doc.image = soleos_doc.image
		lms_doc.tags = soleos_doc.tags
		lms_doc.video_link = soleos_doc.video_link
		lms_doc.soleos_language = soleos_doc.soleos_language
		lms_doc.soleos_estimated_minutes = soleos_doc.soleos_estimated_minutes
		lms_doc.enable_certification = 0
		lms_doc.paid_certificate = 0
		if hasattr(lms_doc, "soleos_training_app"):
			lms_doc.soleos_training_app = soleos_doc.get("training_app") or ""
		if hasattr(lms_doc, "soleos_due_date"):
			lms_doc.soleos_due_date = soleos_doc.get("due_date")
		if hasattr(lms_doc, "soleos_default_due_days"):
			lms_doc.soleos_default_due_days = soleos_doc.get("default_due_days") or 14
		if hasattr(lms_doc, "soleos_auto_assign"):
			lms_doc.soleos_auto_assign = int(soleos_doc.get("auto_assign_by_role") or 0)
		if lms_doc.published and not lms_doc.published_on:
			lms_doc.published_on = today()

		lms_doc.save(ignore_permissions=True)

		if soleos_doc.lms_course != lms_doc.name:
			frappe.db.set_value("Soleos Course", soleos_doc.name, "lms_course", lms_doc.name, update_modified=False)
			soleos_doc.lms_course = lms_doc.name
	finally:
		frappe.flags.in_soleos_course_sync = False


def sync_from_lms_course(doc, method=None):
	"""Hooked to LMS Course after_insert / on_update to keep Soleos Course list in sync."""
	if getattr(frappe.flags, "in_soleos_course_sync", False) or frappe.flags.in_import or frappe.flags.in_patch:
		return

	frappe.flags.in_soleos_course_sync = True
	try:
		existing = frappe.db.get_value("Soleos Course", {"lms_course": doc.name}, "name")
		if existing:
			sc = frappe.get_doc("Soleos Course", existing)
		else:
			sc = frappe.new_doc("Soleos Course")
			sc.lms_course = doc.name

		sc.title = doc.title
		sc.short_introduction = doc.short_introduction or doc.title
		sc.description = doc.description or doc.short_introduction or doc.title
		sc.published = int(doc.published or 0)
		sc.status = doc.status or "Approved"
		sc.category = doc.category
		sc.image = doc.image
		sc.tags = doc.tags
		sc.video_link = doc.video_link
		sc.soleos_language = doc.get("soleos_language") or "en"
		sc.soleos_estimated_minutes = doc.get("soleos_estimated_minutes") or 0
		sc.save(ignore_permissions=True)
	finally:
		frappe.flags.in_soleos_course_sync = False


def sync_existing_lms_courses():
	"""Backfill existing LMS Course records into Soleos Course."""
	if not frappe.db.exists("DocType", "Soleos Course"):
		return
	for name in frappe.get_all("LMS Course", pluck="name"):
		if not frappe.db.exists("Soleos Course", {"lms_course": name}):
			sync_from_lms_course(frappe.get_doc("LMS Course", name))
