from __future__ import annotations

import frappe
from frappe import _

BASE_EMPLOYEE_ROLES = [
	"Employee",
	"Employee Self Service",
	"Desk User",
	"LMS Student",
]

DEPARTMENT_BASE_ROLES: dict[str, list[str]] = {
	"Human Resources - S": ["HR User", "Interviewer", "Soleos IT Trainer"],
	"Sales - S": ["Sales User", "Delivery User", "Insights User"],
	"Marketing - S": ["Sales User", "Blogger", "Newsletter Manager", "Insights User"],
	"Purchase - S": ["Purchase User", "Item Manager", "Stock User"],
	"Accounts - S": ["Accounts User", "Auditor", "Insights User"],
	"Operations - S": ["Projects User", "Stock User", "Fulfillment User"],
	"Production - S": ["Manufacturing User", "Stock User", "Projects User"],
	"Dispatch - S": ["Stock User", "Delivery User", "Fulfillment User"],
	"Customer Service - S": ["Support Team", "Agent", "Knowledge Base Contributor"],
	"Quality Management - S": ["Quality Manager", "Manufacturing User", "Stock User"],
	"Research & Development - S": ["Projects User", "Item Manager", "Insights User", "Course Creator"],
	"Legal - S": ["Accounts User", "Purchase User", "Sales User", "Auditor"],
	"Management - S": [
		"HR User",
		"Sales User",
		"Purchase User",
		"Accounts User",
		"Projects User",
		"Stock User",
		"Insights User",
		"Report Manager",
		"Dashboard Manager",
	],
}

DEPARTMENT_MANAGER_ROLES: dict[str, list[str]] = {
	"Human Resources - S": ["HR Manager", "Leave Approver", "Expense Approver"],
	"Sales - S": ["Sales Manager", "Sales Master Manager", "Leave Approver", "Expense Approver"],
	"Marketing - S": ["Marketing Manager", "Sales Manager", "Leave Approver", "Expense Approver"],
	"Purchase - S": ["Purchase Manager", "Purchase Master Manager", "Leave Approver", "Expense Approver"],
	"Accounts - S": ["Accounts Manager", "Leave Approver", "Expense Approver"],
	"Operations - S": ["Projects Manager", "Leave Approver", "Expense Approver"],
	"Production - S": ["Manufacturing Manager", "Leave Approver", "Expense Approver"],
	"Dispatch - S": ["Stock Manager", "Delivery Manager", "Leave Approver", "Expense Approver"],
	"Customer Service - S": ["Agent Manager", "Knowledge Base Editor", "Leave Approver", "Expense Approver"],
	"Quality Management - S": ["Quality Manager", "Manufacturing Manager", "Leave Approver", "Expense Approver"],
	"Research & Development - S": ["Projects Manager", "Insights Admin", "Instructor", "Leave Approver", "Expense Approver"],
	"Legal - S": ["Accounts Manager", "Leave Approver", "Expense Approver"],
	"Management - S": [
		"HR Manager",
		"Sales Manager",
		"Purchase Manager",
		"Accounts Manager",
		"Projects Manager",
		"Stock Manager",
		"Agent Manager",
		"Insights Admin",
		"Soleos IT Trainer",
		"Leave Approver",
		"Expense Approver",
	],
}

MANAGER_KEYWORDS = (
	"manager",
	"head",
	"lead",
	"director",
	"vp",
	"vice president",
	"chief",
	"ceo",
	"cfo",
	"cto",
)


def _is_leadership_designation(designation: str | None) -> bool:
	d = (designation or "").lower()
	return any(kw in d for kw in MANAGER_KEYWORDS)


def _compute_roles_for_employee(emp, manager_emp_ids: set[str], valid_roles: set[str]) -> list[str]:
	roles = list(BASE_EMPLOYEE_ROLES)
	dept = emp.get("department") or ""
	roles.extend(DEPARTMENT_BASE_ROLES.get(dept, []))
	is_leader = _is_leadership_designation(emp.get("designation")) or (emp["name"] in manager_emp_ids)
	if is_leader:
		roles.extend(DEPARTMENT_MANAGER_ROLES.get(dept, ["Leave Approver", "Expense Approver"]))
		roles.extend(["Leave Approver", "Expense Approver"])
	return [r for r in dict.fromkeys(roles) if r in valid_roles]


def sync_employees_users_and_roles(default_password: str = "Soleos@2026") -> dict:
	"""Ensure every active Employee in soleos has a matching enabled User and functional Roles."""
	valid_roles = set(frappe.get_all("Role", pluck="name"))
	employees = frappe.get_all(
		"Employee",
		fields=[
			"name",
			"first_name",
			"middle_name",
			"last_name",
			"employee_name",
			"user_id",
			"company_email",
			"department",
			"designation",
			"reports_to",
			"company",
			"status",
		],
		order_by="name asc",
	)
	manager_emp_ids = {e.reports_to for e in employees if e.reports_to}
	emp_by_name = {e.name: e for e in employees}

	created_users = 0
	updated_users = 0
	roles_assigned = 0
	prev_in_import = getattr(frappe.flags, "in_import", False)
	frappe.flags.in_import = True
	try:
		for emp in employees:
			is_active = emp.status == "Active"
			if emp.name == "HR-EMP-00001" and not emp.company_email:
				frappe.db.set_value("Employee", emp.name, "company_email", "admin@soleosenergy.com", update_modified=False)
				emp.company_email = "admin@soleosenergy.com"

			email = emp.user_id or emp.company_email
			if not email:
				slug = frappe.scrub(emp.employee_name or emp.name).replace("_", ".")
				num = emp.name.split("-")[-1].lstrip("0") or "1"
				email = f"{slug}.{num}@soleos.local"
				frappe.db.set_value("Employee", emp.name, "company_email", email, update_modified=False)

			if emp.user_id == "Administrator":
				user_doc = frappe.get_doc("User", "Administrator")
				existing_roles = {r.role for r in user_doc.roles}
				if "Employee" not in existing_roles and "Employee" in valid_roles:
					user_doc.append("roles", {"role": "Employee"})
					user_doc.save(ignore_permissions=True)
				continue

			target_enabled = 1 if is_active else 0
			if frappe.db.exists("User", email):
				user_doc = frappe.get_doc("User", email)
				changed = False
				if int(user_doc.enabled or 0) != target_enabled:
					user_doc.enabled = target_enabled
					changed = True
				if user_doc.user_type != "System User":
					user_doc.user_type = "System User"
					changed = True
				if emp.first_name and user_doc.first_name != emp.first_name:
					user_doc.first_name = emp.first_name
					changed = True
				if (emp.middle_name or "") != (user_doc.middle_name or ""):
					user_doc.middle_name = emp.middle_name or ""
					changed = True
				if (emp.last_name or "") != (user_doc.last_name or ""):
					user_doc.last_name = emp.last_name or ""
					changed = True
			else:
				if not is_active:
					continue
				user_doc = frappe.get_doc(
					{
						"doctype": "User",
						"email": email,
						"first_name": emp.first_name or emp.employee_name,
						"middle_name": emp.middle_name or "",
						"last_name": emp.last_name or "",
						"enabled": 1,
						"user_type": "System User",
						"send_welcome_email": 0,
						"new_password": default_password,
					}
				)
				user_doc.insert(ignore_permissions=True)
				created_users += 1
				changed = False

			if emp.user_id != user_doc.name:
				frappe.db.set_value("Employee", emp.name, "user_id", user_doc.name, update_modified=False)
				emp.user_id = user_doc.name

			if is_active:
				target_roles = _compute_roles_for_employee(emp, manager_emp_ids, valid_roles)
				existing_roles = {r.role for r in user_doc.roles}
				missing_roles = [r for r in target_roles if r not in existing_roles]
				if missing_roles:
					for role in missing_roles:
						user_doc.append("roles", {"role": role})
					roles_assigned += len(missing_roles)
					changed = True

			if changed:
				user_doc.save(ignore_permissions=True)
				updated_users += 1

			frappe.defaults.set_user_default("Company", emp.company or "soleos", user=user_doc.name)
	finally:
		frappe.flags.in_import = prev_in_import

	# Second pass: align leave/expense/shift approvers to reporting manager's user_id
	approvers_updated = 0
	for emp in employees:
		mgr = emp_by_name.get(emp.reports_to) if emp.reports_to else None
		mgr_user = mgr.user_id if (mgr and mgr.user_id) else None
		if mgr_user and mgr_user != emp.user_id:
			frappe.db.set_value(
				"Employee",
				emp.name,
				{
					"leave_approver": mgr_user,
					"expense_approver": mgr_user,
					"shift_request_approver": mgr_user,
				},
				update_modified=False,
			)
			approvers_updated += 1

	return {
		"employees_total": len(employees),
		"created_users": created_users,
		"updated_users": updated_users,
		"roles_added": roles_assigned,
		"approvers_updated": approvers_updated,
	}


def sync_cross_app_ownership_and_agents() -> dict:
	"""Align CRM Deals/Leads, Open Deals, Helpdesk Agents, and LMS Enrollments with Soleos Employees."""
	sales_users = frappe.get_all(
		"Employee",
		filters={"department": "Sales - S", "status": "Active", "user_id": ["is", "set"]},
		pluck="user_id",
		order_by="name asc",
		limit=10,
	)
	purchase_users = frappe.get_all(
		"Employee",
		filters={"department": "Purchase - S", "status": "Active", "user_id": ["is", "set"]},
		pluck="user_id",
		order_by="name asc",
		limit=5,
	)
	ops_users = frappe.get_all(
		"Employee",
		filters={"department": "Operations - S", "status": "Active", "user_id": ["is", "set"]},
		pluck="user_id",
		order_by="name asc",
		limit=5,
	)
	cs_users = frappe.get_all(
		"Employee",
		filters={"department": "Customer Service - S", "status": "Active", "user_id": ["is", "set"]},
		fields=["user_id", "employee_name"],
		order_by="name asc",
		limit=10,
	)

	crm_updated = 0
	if sales_users:
		for idx, name in enumerate(frappe.get_all("CRM Lead", filters={"lead_owner": "Administrator"}, pluck="name")):
			owner = sales_users[idx % len(sales_users)]
			frappe.db.set_value("CRM Lead", name, "lead_owner", owner, update_modified=False)
			crm_updated += 1
		for idx, name in enumerate(frappe.get_all("CRM Deal", filters={"deal_owner": "Administrator"}, pluck="name")):
			owner = sales_users[idx % len(sales_users)]
			frappe.db.set_value("CRM Deal", name, "deal_owner", owner, update_modified=False)
			crm_updated += 1

	open_deal_pool = list(dict.fromkeys(sales_users[:3] + purchase_users[:2] + ops_users[:2]))
	open_deals_updated = 0
	if open_deal_pool:
		for idx, name in enumerate(frappe.get_all("Open Deal", filters={"owner": "Administrator"}, pluck="name")):
			owner = open_deal_pool[idx % len(open_deal_pool)]
			frappe.db.set_value("Open Deal", name, "owner", owner, update_modified=False)
			open_deals_updated += 1

	hd_agents_created = 0
	if frappe.db.exists("DocType", "HD Agent"):
		for cs in cs_users[:6]:
			if not frappe.db.exists("HD Agent", {"user": cs.user_id}):
				frappe.get_doc(
					{
						"doctype": "HD Agent",
						"user": cs.user_id,
						"agent_name": cs.employee_name,
						"is_active": 1,
					}
				).insert(ignore_permissions=True)
				hd_agents_created += 1

	lms_enrollments_created = 0
	if frappe.db.exists("DocType", "LMS Course") and frappe.db.exists("DocType", "LMS Enrollment"):
		courses = frappe.get_all("LMS Course", filters={"published": 1}, pluck="name", limit=3)
		key_emp_users = frappe.get_all(
			"Employee",
			filters={"status": "Active", "user_id": ["is", "set"]},
			pluck="user_id",
			order_by="name asc",
			limit=15,
		)
		for course in courses:
			for user in key_emp_users:
				if user == "Administrator":
					continue
				if not frappe.db.exists("LMS Enrollment", {"course": course, "member": user}):
					frappe.get_doc(
						{
							"doctype": "LMS Enrollment",
							"course": course,
							"member": user,
							"member_type": "Student",
						}
					).insert(ignore_permissions=True)
					lms_enrollments_created += 1

	return {
		"crm_records_assigned": crm_updated,
		"open_deals_assigned": open_deals_updated,
		"hd_agents_created": hd_agents_created,
		"lms_enrollments_created": lms_enrollments_created,
	}


@frappe.whitelist()
def sync_all_company_data() -> dict:
	"""Synchronize Employees, Users, Roles, Approvers, and Cross-App ownership across soleos."""
	if frappe.session.user != "Administrator" and "System Manager" not in frappe.get_roles():
		frappe.throw(_("Only System Manager or Administrator can run company-wide sync."), frappe.PermissionError)

	emp_res = sync_employees_users_and_roles()
	app_res = sync_cross_app_ownership_and_agents()
	frappe.clear_cache()
	frappe.db.commit()
	return {"employees_sync": emp_res, "cross_app_sync": app_res}
