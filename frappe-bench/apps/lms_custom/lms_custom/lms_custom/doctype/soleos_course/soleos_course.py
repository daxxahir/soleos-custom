import frappe
from frappe.model.document import Document


class SoleosCourse(Document):
	def on_update(self):
		if getattr(frappe.flags, "in_soleos_course_sync", False):
			return
		from lms_custom.course_sync import sync_to_lms_course
		sync_to_lms_course(self)
		if self.published and self.auto_assign_by_role and self.lms_course:
			from lms_custom.it_training import auto_assign_course_to_matching_employees
			auto_assign_course_to_matching_employees(self)
