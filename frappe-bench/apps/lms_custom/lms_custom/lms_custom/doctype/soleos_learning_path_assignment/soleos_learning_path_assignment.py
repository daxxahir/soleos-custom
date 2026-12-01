# Copyright (c) 2026, Soleos and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import now_datetime


class SoleosLearningPathAssignment(Document):
	def validate(self):
		if not self.program and not self.course:
			frappe.throw(_("Please specify either an LMS Program or an LMS Course."))

		if self.status == "Overridden" and not self.is_overridden:
			self.is_overridden = 1

		if self.is_overridden:
			if not (self.override_reason or "").strip():
				frappe.throw(_("Override Reason is required when an assignment is overridden."))
			if not self.overridden_by:
				self.overridden_by = frappe.session.user
			if not self.overridden_on:
				self.overridden_on = now_datetime()


def _is_privileged(user: str) -> bool:
	roles = set(frappe.get_roles(user))
	return bool(roles & {"System Manager", "HR Manager", "HR User", "Moderator"})


def get_permission_query_conditions(user: str | None = None) -> str:
	user = user or frappe.session.user
	if user == "Administrator" or _is_privileged(user):
		return ""
	emp = frappe.db.get_value("Employee", {"user_id": user}, "name")
	if not emp:
		return f"`tabSoleos Learning Path Assignment`.user = {frappe.db.escape(user)}"
	subordinates = frappe.get_all("Employee", filters={"reports_to": emp}, pluck="name")
	allowed = [emp] + subordinates
	escaped = ", ".join(frappe.db.escape(e) for e in allowed)
	return f"`tabSoleos Learning Path Assignment`.employee IN ({escaped})"


def has_permission(doc, ptype="read", user=None) -> bool:
	user = user or frappe.session.user
	if user == "Administrator" or _is_privileged(user):
		return True
	if doc.user == user:
		return ptype == "read"
	emp = frappe.db.get_value("Employee", {"user_id": user}, "name")
	if emp and doc.employee:
		if doc.employee == emp:
			return ptype == "read"
		reports_to = frappe.db.get_value("Employee", doc.employee, "reports_to")
		if reports_to == emp:
			return ptype == "read"
	return False
