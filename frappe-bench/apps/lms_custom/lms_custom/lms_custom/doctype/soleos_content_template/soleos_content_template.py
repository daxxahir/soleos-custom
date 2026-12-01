import frappe
from frappe import _
from frappe.model.document import Document


class SoleosContentTemplate(Document):
	def validate(self):
		if not self.blocks:
			frappe.throw(_("Please add at least one block to the content template."))
