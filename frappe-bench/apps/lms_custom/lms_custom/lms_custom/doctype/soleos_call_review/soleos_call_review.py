import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import add_days, now_datetime, today


class SoleosCallReview(Document):
	def validate(self):
		if (self.recording_reference or self.transcript_excerpt) and not self.consent_obtained:
			frappe.throw(_("Participant consent is required before storing call recording or transcript data."))
		if self.consent_obtained and not self.consent_recorded_on:
			self.consent_recorded_on = now_datetime()
		if not self.retention_until:
			self.retention_until = add_days(today(), 90)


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
	return f"`tabSoleos Call Review`.employee IN ({esc})"


def has_permission(doc, ptype="read", user=None) -> bool:
	user = user or frappe.session.user
	if _is_privileged(user):
		return True
	emp = frappe.db.get_value("Employee", {"user_id": user}, "name")
	if not emp:
		return False
	subs = set(frappe.get_all("Employee", filters={"reports_to": emp}, pluck="name"))
	return doc.employee == emp or doc.employee in subs
