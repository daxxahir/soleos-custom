# Copyright (c) 2026, Soleos and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class SoleosLearningPathRule(Document):
	def validate(self):
		if not self.program and not self.course:
			frappe.throw(_("Please specify at least an LMS Program or an LMS Course."))
		if self.due_days is not None and self.due_days < 0:
			frappe.throw(_("Due Days cannot be negative."))
