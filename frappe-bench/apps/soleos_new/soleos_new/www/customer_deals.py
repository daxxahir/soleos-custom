from __future__ import annotations

import frappe

from soleos_new.services.customer_portal_service import (
	get_customers_for_user,
	is_internal_portal_reviewer,
)

no_cache = 1


def get_context(context):
	"""Populate context for the /customer-deals Customer Portal view."""
	if frappe.session.user == "Guest":
		frappe.local.flags.redirect_location = "/login?redirect-to=/customer-deals"
		raise frappe.Redirect

	context.title = "My Open Deals | Soleos Portal"
	context.csrf_token = frappe.sessions.get_csrf_token()
	frappe.db.commit()  # nosempgrep
	context.user = frappe.session.user
	context.user_fullname = frappe.utils.get_fullname(frappe.session.user) or frappe.session.user
	context.is_reviewer = is_internal_portal_reviewer(frappe.session.user)
	context.linked_customers = get_customers_for_user(frappe.session.user)
	context.initial_deal = frappe.form_dict.get("deal") or ""
	context.initial_customer = frappe.form_dict.get("customer") or ""
	return context
