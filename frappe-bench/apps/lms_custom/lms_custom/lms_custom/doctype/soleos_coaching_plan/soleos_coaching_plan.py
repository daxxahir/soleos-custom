import frappe
from frappe.model.document import Document


class SoleosCoachingPlan(Document):
	pass


def _is_privileged(user: str) -> bool:
	return user == "Administrator" or bool(set(frappe.get_roles(user)) & {"System Manager", "Moderator", "HR Manager"})


def get_permission_query_conditions(user: str | None = None) -> str:
	user = user or frappe.session.user
	if _is_privileged(user):
		return ""
	emp = frappe.db.get_value("Employee", {"user_id": user}, "name")
	if not emp:
		return "1=0"
	esc = frappe.db.escape(emp)
	return f"(`tabSoleos Coaching Plan`.employee = {esc} OR `tabSoleos Coaching Plan`.manager = {esc})"


def has_permission(doc, ptype="read", user=None) -> bool:
	user = user or frappe.session.user
	if _is_privileged(user):
		return True
	emp = frappe.db.get_value("Employee", {"user_id": user}, "name")
	return bool(emp and (doc.employee == emp or doc.manager == emp))
