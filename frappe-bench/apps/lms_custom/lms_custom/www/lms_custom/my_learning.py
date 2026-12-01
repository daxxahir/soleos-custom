import frappe
from frappe import _


def get_context(context):
	if frappe.session.user == "Guest":
		frappe.throw(_("Please log in to access Soleos Learning Hub."), frappe.PermissionError)

	user = frappe.session.user
	emp = frappe.db.get_value("Employee", {"user_id": user}, ["name", "employee_name"], as_dict=True)

	context.no_cache = 1
	context.title = _("My Learning Hub")
	context.employee = emp
	context.user_language = frappe.db.get_value("User", user, "language") or "en"

	context.assignments = []
	context.milestones = []
	context.manager_milestones = []
	if emp:
		context.assignments = frappe.get_all(
			"Soleos Learning Path Assignment",
			filters={"employee": emp.name, "status": ["!=", "Cancelled"]},
			fields=["name", "program", "course", "status", "progress", "due_date", "assigned_by_type"],
			order_by="due_date asc",
		)
		context.milestones = frappe.get_all(
			"Soleos Onboarding Milestone",
			filters={"employee": emp.name},
			fields=["name", "window", "title", "due_date", "status", "manager_signed_off"],
			order_by="due_date asc",
		)
		context.manager_milestones = frappe.get_all(
			"Soleos Onboarding Milestone",
			filters={"manager": emp.name, "manager_signed_off": 0},
			fields=["name", "employee", "window", "title", "due_date", "status"],
			order_by="due_date asc",
		)

	context.due_reviews = frappe.get_all(
		"Soleos Learning Review Schedule",
		filters={"user": user, "status": "Due"},
		fields=["name", "course", "quiz", "question", "interval_days", "next_review_date"],
		order_by="next_review_date asc",
	)
