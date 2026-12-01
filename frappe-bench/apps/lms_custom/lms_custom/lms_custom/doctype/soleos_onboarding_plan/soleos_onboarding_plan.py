# Copyright (c) 2026, Soleos and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import add_days, getdate


DEFAULT_MILESTONES = [
	(30, "30 Days", "30-Day Foundation & Compliance", "Complete core onboarding courses, company policies, and initial orientation."),
	(60, "60 Days", "60-Day Role & Product Mastery", "Complete role-specific learning paths, product modules, and manager check-in."),
	(90, "90 Days", "90-Day Readiness & Certification", "Complete practical assessments, role-play/simulations, and 90-day manager sign-off."),
]


class SoleosOnboardingPlan(Document):
	def after_insert(self):
		self.ensure_default_milestones()

	def ensure_default_milestones(self):
		if frappe.db.exists("Soleos Onboarding Milestone", {"plan": self.name}):
			return
		start = getdate(self.start_date)
		for offset_days, window, title, activities in DEFAULT_MILESTONES:
			frappe.get_doc({
				"doctype": "Soleos Onboarding Milestone",
				"plan": self.name,
				"window": window,
				"title": title,
				"activities": activities,
				"due_date": add_days(start, offset_days),
				"status": "Pending",
			}).insert(ignore_permissions=True)

	def recalculate_completion(self):
		milestones = frappe.get_all(
			"Soleos Onboarding Milestone",
			filters={"plan": self.name},
			fields=["status", "manager_signed_off"],
		)
		if not milestones:
			pct = 0.0
		else:
			done = sum(1 for m in milestones if m.status == "Completed" and m.manager_signed_off)
			pct = round((done / len(milestones)) * 100.0, 2)

		new_status = self.status
		if milestones and pct >= 100.0 and self.status == "Active":
			new_status = "Completed"

		frappe.db.set_value(
			"Soleos Onboarding Plan",
			self.name,
			{"completion_percentage": pct, "status": new_status},
			update_modified=False,
		)


def _is_privileged(user: str) -> bool:
	roles = set(frappe.get_roles(user))
	return bool(roles & {"System Manager", "HR Manager", "HR User"})


def get_permission_query_conditions(user: str | None = None) -> str:
	user = user or frappe.session.user
	if user == "Administrator" or _is_privileged(user):
		return ""
	emp = frappe.db.get_value("Employee", {"user_id": user}, "name")
	if not emp:
		return "1=0"
	esc_emp = frappe.db.escape(emp)
	return f"(`tabSoleos Onboarding Plan`.employee = {esc_emp} OR `tabSoleos Onboarding Plan`.manager = {esc_emp})"


def has_permission(doc, ptype="read", user=None) -> bool:
	user = user or frappe.session.user
	if user == "Administrator" or _is_privileged(user):
		return True
	emp = frappe.db.get_value("Employee", {"user_id": user}, "name")
	if not emp:
		return False
	if doc.employee == emp or doc.manager == emp:
		return ptype == "read"
	return False
