import frappe
from frappe import _
from lms_custom.authoring import AUTHOR_ROLES, REVIEWER_ROLES


def get_context(context):
	user = frappe.session.user
	roles = set(frappe.get_roles(user))
	if user == "Guest" or (user != "Administrator" and not (roles & AUTHOR_ROLES)):
		frappe.throw(_("Only authorized content authors can access Content Authoring."), frappe.PermissionError)

	context.no_cache = 1
	context.title = _("Soleos Content Authoring")
	context.is_reviewer = user == "Administrator" or bool(roles & REVIEWER_ROLES)
	context.templates = frappe.get_all(
		"Soleos Content Template",
		filters={"enabled": 1},
		fields=["name", "template_name", "category", "description", "requires_review"],
		order_by="template_name asc",
	)
	context.courses = frappe.get_all("LMS Course", fields=["name", "title"], order_by="title asc")
	context.quizzes = frappe.get_all("LMS Quiz", fields=["name", "title"], order_by="title asc")
	draft_filters = {} if context.is_reviewer else {"author": user}
	context.drafts = frappe.get_all(
		"Soleos Content Draft",
		filters=draft_filters,
		fields=["name", "title", "template", "status", "course", "target_lesson", "modified"],
		order_by="modified desc",
		limit=50,
	)
