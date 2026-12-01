import frappe
from frappe import _
from lms_custom.it_training import (
	_is_admin_or_trainer,
	get_admin_course_progress_matrix,
	get_my_role_courses,
)


def get_context(context):
	user = frappe.session.user
	if user == "Guest":
		frappe.throw(_("Please log in to access Soleos IT Training."), frappe.PermissionError)

	context.no_cache = 1
	context.title = _("IT Feature Training & Progress")
	context.is_trainer_or_admin = _is_admin_or_trainer(user) or ("HR Manager" in frappe.get_roles(user))
	context.can_manage = _is_admin_or_trainer(user)
	context.roles_list = frappe.get_all("Role", filters={"disabled": 0}, pluck="name", order_by="name asc")
	context.my_courses = get_my_role_courses()

	if context.is_trainer_or_admin:
		matrix = get_admin_course_progress_matrix()
		context.courses = matrix["courses"]
		context.employee_progress = matrix["employee_progress"]
	else:
		context.courses = []
		context.employee_progress = []
