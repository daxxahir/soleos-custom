from __future__ import annotations

import frappe

from .crm_seeder import seed_crm_and_leads
from .hr_payroll_seeder import seed_hr_and_payroll
from .masters_and_stock import seed_masters_and_opening_stock
from .open_deal_and_erp_seeder import seed_open_deals_and_erp_transactions
from .projects_seeder import seed_projects_tasks_timesheets
from .support_lms_seeder import seed_helpdesk_blog_and_lms


@frappe.whitelist()
def seed_one_year_company_data() -> dict:
	"""Idempotently populate 12 months (Dec 2025 – Dec 2026) of MW-scale Solar EPC data across all modules."""
	frappe.set_user("Administrator")
	results = {
		"masters": seed_masters_and_opening_stock(),
		"crm": seed_crm_and_leads(),
		"open_deals_and_erp": seed_open_deals_and_erp_transactions(),
		"projects": seed_projects_tasks_timesheets(),
		"hr_and_payroll": seed_hr_and_payroll(),
		"support_and_lms": seed_helpdesk_blog_and_lms(),
	}
	frappe.clear_cache()
	frappe.db.commit()
	return results
