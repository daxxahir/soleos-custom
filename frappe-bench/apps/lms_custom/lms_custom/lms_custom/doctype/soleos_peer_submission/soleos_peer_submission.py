import frappe
from frappe.model.document import Document


class SoleosPeerSubmission(Document):
	pass


def _is_moderator(user: str) -> bool:
	return user == "Administrator" or bool(set(frappe.get_roles(user)) & {"System Manager", "Moderator"})


def get_permission_query_conditions(user: str | None = None) -> str:
	user = user or frappe.session.user
	if _is_moderator(user):
		return ""
	return f"(`tabSoleos Peer Submission`.moderation_status = 'Approved' OR `tabSoleos Peer Submission`.author = {frappe.db.escape(user)})"


def has_permission(doc, ptype="read", user=None) -> bool:
	user = user or frappe.session.user
	if _is_moderator(user):
		return True
	if doc.author == user:
		return ptype in ("read", "create", "write")
	return doc.moderation_status == "Approved" and ptype == "read"
