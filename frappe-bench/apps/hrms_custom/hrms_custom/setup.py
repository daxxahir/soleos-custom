import frappe


def setup_all():
	"""Master setup hook executed after install and after migrate."""
	frappe.logger("hrms_custom").info("Running HRMS Custom setup...")
	setup_custom_fields()
	setup_property_setters()
	frappe.clear_cache()
	frappe.logger("hrms_custom").info("HRMS Custom setup completed.")


def setup_custom_fields():
	"""Create or update Custom Fields for HRMS DocTypes."""
	pass


def setup_property_setters():
	"""Create or update Property Setters for HRMS DocTypes."""
	pass
