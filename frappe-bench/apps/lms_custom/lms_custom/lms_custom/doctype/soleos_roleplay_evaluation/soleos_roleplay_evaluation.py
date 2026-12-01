import frappe
from frappe.model.document import Document


class SoleosRoleplayEvaluation(Document):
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
	subs = frappe.get_all("Employee", filters={"reports_to": emp}, pluck="name")
	esc = ", ".join(frappe.db.escape(e) for e in [emp] + subs)
	return f"`tabSoleos Roleplay Evaluation`.employee IN ({esc})"


def has_permission(doc, ptype="read", user=None) -> bool:
	user = user or frappe.session.user
	if _is_privileged(user):
		return True
	emp = frappe.db.get_value("Employee", {"user_id": user}, "name")
	if not emp:
		return False
	subs = set(frappe.get_all("Employee", filters={"reports_to": emp}, pluck="name"))
	return doc.employee == emp or doc.employee in subs
