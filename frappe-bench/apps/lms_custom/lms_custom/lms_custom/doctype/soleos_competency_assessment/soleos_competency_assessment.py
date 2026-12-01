import frappe
from frappe.model.document import Document


class SoleosCompetencyAssessment(Document):
	def validate(self):
		target = self.target_level or frappe.db.get_value("Soleos Competency", self.competency, "target_level") or 80.0
		self.target_level = float(target)
		self.gap_score = round(max(0.0, self.target_level - float(self.score or 0)), 2)

	def after_insert(self):
		if self.gap_score > 0 and not self.auto_assigned_path:
			from lms_custom.analytics import assign_remediation_for_gap
			assign_remediation_for_gap(self)


def _is_privileged(user: str) -> bool:
	return user == "Administrator" or bool(set(frappe.get_roles(user)) & {"System Manager", "HR Manager", "Moderator"})


def get_permission_query_conditions(user: str | None = None) -> str:
	user = user or frappe.session.user
	if _is_privileged(user):
		return ""
	emp = frappe.db.get_value("Employee", {"user_id": user}, "name")
	if not emp:
		return "1=0"
	subs = frappe.get_all("Employee", filters={"reports_to": emp}, pluck="name")
	esc = ", ".join(frappe.db.escape(e) for e in [emp] + subs)
	return f"`tabSoleos Competency Assessment`.employee IN ({esc})"


def has_permission(doc, ptype="read", user=None) -> bool:
	user = user or frappe.session.user
	if _is_privileged(user):
		return True
	emp = frappe.db.get_value("Employee", {"user_id": user}, "name")
	if not emp:
		return False
	subs = set(frappe.get_all("Employee", filters={"reports_to": emp}, pluck="name"))
	return doc.employee == emp or doc.employee in subs
