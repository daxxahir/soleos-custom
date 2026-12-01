import frappe


def extend_bootinfo(bootinfo):
	"""Expose hrms_custom feature metadata in bootinfo for Desk and HRMS SPA."""
	bootinfo.hrms_custom = {
		"app": "hrms_custom",
		"version": "0.0.1",
	}


@frappe.whitelist()
def ping() -> dict:
	"""Health check endpoint confirming hrms_custom is installed and active."""
	return {"app": "hrms_custom", "status": "ok"}


@frappe.whitelist()
def get_current_user_info() -> dict:
	"""Override wrapper for hrms.api.get_current_user_info."""
	from hrms.api import get_current_user_info as base_get_current_user_info

	user = base_get_current_user_info()
	if isinstance(user, dict):
		user.setdefault("hrms_custom_active", True)
	return user


@frappe.whitelist()
def get_current_employee_info() -> dict | None:
	"""Override wrapper for hrms.api.get_current_employee_info."""
	from hrms.api import get_current_employee_info as base_get_current_employee_info

	return base_get_current_employee_info()
