import frappe
from frappe.model.document import Document


class SoleosRoleplaySession(Document):
	pass


def _is_privileged(user: str) -> bool:
	return user == "Administrator" or bool(set(frappe.get_roles(user)) & {"System Manager", "Moderator", "HR Manager"})


def _allowed_employees(user: str) -> list[str]:
	emp = frappe.db.get_value("Employee", {"user_id": user}, "name")
	if not emp:
		return []
	subs = frappe.get_all("Employee", filters={"reports_to": emp}, pluck="name")
	return [emp] + subs


def get_permission_query_conditions(user: str | None = None) -> str:
	user = user or frappe.session.user
	if _is_privileged(user):
		return ""
	emps = _allowed_employees(user)
	if not emps:
		return f"`tabSoleos Roleplay Session`.user = {frappe.db.escape(user)}"
	esc = ", ".join(frappe.db.escape(e) for e in emps)
	return f"`tabSoleos Roleplay Session`.employee IN ({esc})"


def has_permission(doc, ptype="read", user=None) -> bool:
	user = user or frappe.session.user
	if _is_privileged(user):
		return True
	return doc.employee in _allowed_employees(user) or doc.user == user
