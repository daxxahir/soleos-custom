# Copyright (c) 2026, Soleos and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import now_datetime, today


def _is_hr_or_admin(user: str) -> bool:
	return user == "Administrator" or bool(set(frappe.get_roles(user)) & {"System Manager", "HR Manager"})


class SoleosOnboardingMilestone(Document):
	def validate(self):
		if self.manager_signed_off:
			user = frappe.session.user
			plan_manager_user = frappe.db.get_value("Soleos Onboarding Plan", self.plan, "manager_user")
			if not _is_hr_or_admin(user) and user != plan_manager_user:
				frappe.throw(_("Only the assigned manager or HR Manager can sign off this milestone."))
			if not self.signed_off_by:
				self.signed_off_by = user
			if not self.signed_off_on:
				self.signed_off_on = now_datetime()
			self.status = "Completed"
			if not self.completed_on:
				self.completed_on = today()

	def on_update(self):
		if self.plan and frappe.db.exists("Soleos Onboarding Plan", self.plan):
			frappe.get_doc("Soleos Onboarding Plan", self.plan).recalculate_completion()

	def on_trash(self):
		if self.plan and frappe.db.exists("Soleos Onboarding Plan", self.plan):
			frappe.get_doc("Soleos Onboarding Plan", self.plan).recalculate_completion()


def get_permission_query_conditions(user: str | None = None) -> str:
	user = user or frappe.session.user
	if _is_hr_or_admin(user) or "HR User" in frappe.get_roles(user):
		return ""
	emp = frappe.db.get_value("Employee", {"user_id": user}, "name")
	if not emp:
		return "1=0"
	esc_emp = frappe.db.escape(emp)
	return f"(`tabSoleos Onboarding Milestone`.employee = {esc_emp} OR `tabSoleos Onboarding Milestone`.manager = {esc_emp})"


def has_permission(doc, ptype="read", user=None) -> bool:
	user = user or frappe.session.user
	if _is_hr_or_admin(user) or "HR User" in frappe.get_roles(user):
		return True
	emp = frappe.db.get_value("Employee", {"user_id": user}, "name")
	if not emp:
		return False
	if doc.manager == emp:
		return ptype in ("read", "write")
	if doc.employee == emp:
		return ptype in ("read", "write")
	return False
