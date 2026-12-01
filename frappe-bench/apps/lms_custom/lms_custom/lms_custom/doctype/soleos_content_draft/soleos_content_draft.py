import frappe
from frappe.model.document import Document


class SoleosContentDraft(Document):
	def before_save(self):
		if not self.author:
			self.author = frappe.session.user
		from lms_custom.authoring import render_blocks_to_markdown
		self.rendered_markdown = render_blocks_to_markdown(self.blocks or [])


def _is_reviewer(user: str) -> bool:
	return user == "Administrator" or bool(set(frappe.get_roles(user)) & {"System Manager", "Moderator"})


def get_permission_query_conditions(user: str | None = None) -> str:
	user = user or frappe.session.user
	if _is_reviewer(user):
		return ""
	if "Course Creator" in frappe.get_roles(user):
		return f"`tabSoleos Content Draft`.author = {frappe.db.escape(user)}"
	return "1=0"


def has_permission(doc, ptype="read", user=None) -> bool:
	user = user or frappe.session.user
	if _is_reviewer(user):
		return True
	if "Course Creator" in frappe.get_roles(user):
		return doc.author == user and ptype in ("read", "write", "create")
	return False
