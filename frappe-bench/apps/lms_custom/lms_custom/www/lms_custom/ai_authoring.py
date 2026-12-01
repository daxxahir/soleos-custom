import frappe
from frappe import _
from lms_custom.authoring import AUTHOR_ROLES, REVIEWER_ROLES


def get_context(context):
	user = frappe.session.user
	roles = set(frappe.get_roles(user))
	if user == "Guest" or (user != "Administrator" and not (roles & AUTHOR_ROLES)):
		frappe.throw(_("Only authorized content authors can access AI Content Authoring."), frappe.PermissionError)

	context.no_cache = 1
	context.title = _("Soleos AI Content Generator")
	context.is_reviewer = user == "Administrator" or bool(roles & REVIEWER_ROLES)
	context.courses = frappe.get_all("LMS Course", fields=["name", "title"], order_by="title asc")
	draft_filters = {} if context.is_reviewer else {"author": user}
	context.ai_drafts = frappe.get_all(
		"Soleos AI Content Draft",
		filters=draft_filters,
		fields=["name", "lesson_title", "status", "generation_status", "source_format", "modified"],
		order_by="modified desc",
		limit=30,
	)
