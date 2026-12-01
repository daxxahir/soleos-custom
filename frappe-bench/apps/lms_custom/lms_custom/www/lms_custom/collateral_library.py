import frappe
from frappe import _
from lms_custom.collateral import COLLATERAL_AUTHOR_ROLES, get_collateral_library
from lms_custom.lms_custom.doctype.soleos_training_collateral.soleos_training_collateral import PRIVILEGED_ROLES


def get_context(context):
	user = frappe.session.user
	if user == "Guest":
		frappe.throw(_("Please log in to access the Soleos Collateral Library."), frappe.PermissionError)

	roles = set(frappe.get_roles(user))
	context.no_cache = 1
	context.title = _("Training Collateral Library")
	context.is_author = user == "Administrator" or bool(roles & COLLATERAL_AUTHOR_ROLES)
	context.is_approver = user == "Administrator" or bool(roles & PRIVILEGED_ROLES)
	context.categories = frappe.get_all(
		"Soleos Collateral Category",
		filters={"enabled": 1},
		fields=["name", "category_name"],
		order_by="category_name asc",
	)
	context.items = get_collateral_library()
