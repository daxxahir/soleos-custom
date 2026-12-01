# Copyright (c) 2026, Soleos and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document


class SoleosLearningReviewSchedule(Document):
	def before_save(self):
		if self.user and self.question:
			self.unique_key = f"{self.user}::{self.question}"


def _is_privileged(user: str) -> bool:
	return user == "Administrator" or bool(
		set(frappe.get_roles(user)) & {"System Manager", "Moderator", "HR Manager"}
	)


def get_permission_query_conditions(user: str | None = None) -> str:
	user = user or frappe.session.user
	if _is_privileged(user):
		return ""
	return f"`tabSoleos Learning Review Schedule`.user = {frappe.db.escape(user)}"


def has_permission(doc, ptype="read", user=None) -> bool:
	user = user or frappe.session.user
	if _is_privileged(user):
		return True
	return doc.user == user and ptype in ("read", "write")
