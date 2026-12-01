import frappe
from frappe import _
from frappe.model.document import Document


PRIVILEGED_ROLES = {"System Manager", "Moderator", "HR Manager"}


class SoleosTrainingCollateral(Document):
	def validate(self):
		if not self.file and not self.external_link:
			frappe.throw(_("Please attach a File or provide an External Link."))
		if not self.owner_user:
			self.owner_user = frappe.session.user

		# Protect approved/historical versions from in-place content/file overwrite
		if not self.is_new():
			prev_status = frappe.db.get_value("Soleos Training Collateral", self.name, "approval_status")
			if prev_status in ("Approved", "Superseded", "Archived"):
				for immutable_field in ("title", "category", "file", "external_link", "version"):
					if self.has_value_changed(immutable_field):
						frappe.throw(
							_("Approved or historical collateral cannot be modified in place. Create a new version instead.")
						)


def _is_privileged(user: str) -> bool:
	return user == "Administrator" or bool(set(frappe.get_roles(user)) & PRIVILEGED_ROLES)


def _user_matches_allowed_roles(doc, user: str) -> bool:
	allowed = [r.strip() for r in (doc.allowed_roles or "").split(",") if r.strip()]
	if not allowed:
		return True
	return bool(set(frappe.get_roles(user)) & set(allowed))


def get_permission_query_conditions(user: str | None = None) -> str:
	user = user or frappe.session.user
	if _is_privileged(user):
		return ""
	esc_user = frappe.db.escape(user)
	if "Course Creator" in frappe.get_roles(user):
		return f"(`tabSoleos Training Collateral`.approval_status = 'Approved' OR `tabSoleos Training Collateral`.owner_user = {esc_user})"
	return "`tabSoleos Training Collateral`.approval_status = 'Approved'"


def has_permission(doc, ptype="read", user=None) -> bool:
	user = user or frappe.session.user
	if _is_privileged(user):
		return True
	if "Course Creator" in frappe.get_roles(user) and doc.owner_user == user:
		return ptype in ("read", "write", "create")
	if doc.approval_status == "Approved" and ptype == "read":
		return _user_matches_allowed_roles(doc, user)
	return False
