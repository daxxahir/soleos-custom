from datetime import date
import frappe
from frappe import _
from frappe.utils import today


@frappe.whitelist()
def generate_onboarding_plan(employee: str, start_date: str | date | None = None) -> str:
	"""Create an active 30/60/90 onboarding plan for an employee if one does not already exist."""
	existing = frappe.db.get_value(
		"Soleos Onboarding Plan",
		{"employee": employee, "status": ["in", ["Draft", "Active"]]},
		"name",
	)
	if existing:
		return existing

	emp = frappe.get_doc("Employee", employee)
	plan = frappe.get_doc({
		"doctype": "Soleos Onboarding Plan",
		"employee": emp.name,
		"start_date": start_date or emp.date_of_joining or today(),
		"manager": emp.reports_to,
		"status": "Active",
	})
	plan.insert(ignore_permissions=True)
	return plan.name


@frappe.whitelist()
def sign_off_milestone(milestone_name: str, notes: str | None = None):
	"""Manager or HR sign-off for an onboarding milestone."""
	doc = frappe.get_doc("Soleos Onboarding Milestone", milestone_name)
	user = frappe.session.user
	roles = set(frappe.get_roles(user))
	plan_manager_user = frappe.db.get_value("Soleos Onboarding Plan", doc.plan, "manager_user")
	if user != "Administrator" and not (roles & {"System Manager", "HR Manager"}) and user != plan_manager_user:
		frappe.throw(_("Only the assigned manager or HR Manager can sign off this milestone."), frappe.PermissionError)

	doc.manager_signed_off = 1
	if notes is not None:
		doc.notes = notes
	doc.save(ignore_permissions=True)
	return {
		"name": doc.name,
		"status": doc.status,
		"manager_signed_off": doc.manager_signed_off,
		"signed_off_by": doc.signed_off_by,
	}


@frappe.whitelist()
def get_overdue_milestones(manager_user: str | None = None):
	"""Return overdue onboarding milestones visible to the caller (or specified manager)."""
	user = manager_user or frappe.session.user
	roles = set(frappe.get_roles(user))
	filters = {
		"status": ["in", ["Pending", "In Progress", "Awaiting Sign-off", "Overdue"]],
		"due_date": ["<", today()],
		"manager_signed_off": 0,
	}
	if user != "Administrator" and not (roles & {"System Manager", "HR Manager", "HR User"}):
		emp = frappe.db.get_value("Employee", {"user_id": user}, "name")
		if not emp:
			return []
		filters["manager"] = emp

	return frappe.get_all(
		"Soleos Onboarding Milestone",
		filters=filters,
		fields=["name", "plan", "employee", "window", "title", "due_date", "status", "manager"],
		order_by="due_date asc",
	)


def mark_overdue_milestones():
	"""Daily scheduler: mark past-due uncompleted milestones as Overdue."""
	overdue = frappe.get_all(
		"Soleos Onboarding Milestone",
		filters={
			"status": ["in", ["Pending", "In Progress", "Awaiting Sign-off"]],
			"due_date": ["<", today()],
			"manager_signed_off": 0,
		},
		pluck="name",
	)
	for name in overdue:
		frappe.db.set_value("Soleos Onboarding Milestone", name, "status", "Overdue", update_modified=False)
