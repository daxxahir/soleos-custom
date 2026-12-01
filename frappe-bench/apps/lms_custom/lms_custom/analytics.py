import json
import frappe
from frappe import _
from frappe.utils import add_days, date_diff, getdate, now_datetime, today

from lms_custom.assignments import get_employee_country, get_employee_tenure_band


def assign_remediation_for_gap(assessment_doc):
	"""Automatically assign remediation learning when a competency assessment reveals a gap."""
	comp = frappe.get_doc("Soleos Competency", assessment_doc.competency)
	if not comp.related_course and not comp.related_program:
		return None

	emp = frappe.get_doc("Employee", assessment_doc.employee)
	dup_filters = {
		"employee": emp.name,
		"status": ["in", ["Assigned", "In Progress", "Overdue"]],
	}
	if comp.related_course:
		dup_filters["course"] = comp.related_course
	if comp.related_program:
		dup_filters["program"] = comp.related_program

	existing = frappe.db.get_value("Soleos Learning Path Assignment", dup_filters, "name")
	if existing:
		frappe.db.set_value("Soleos Competency Assessment", assessment_doc.name, "auto_assigned_path", existing, update_modified=False)
		return existing

	assignment = frappe.get_doc({
		"doctype": "Soleos Learning Path Assignment",
		"employee": emp.name,
		"user": emp.user_id,
		"program": comp.related_program,
		"course": comp.related_course,
		"assigned_by_type": "Competency Gap",
		"role_snapshot": emp.designation or "",
		"department": emp.department,
		"country": get_employee_country(emp) or None,
		"tenure_band": get_employee_tenure_band(emp.date_of_joining),
		"assigned_date": today(),
		"due_date": add_days(getdate(today()), 14),
		"status": "Assigned",
	}).insert(ignore_permissions=True)

	frappe.db.set_value("Soleos Competency Assessment", assessment_doc.name, "auto_assigned_path", assignment.name, update_modified=False)
	return assignment.name


@frappe.whitelist()
def calculate_readiness_for_employee(employee: str) -> dict:
	"""Calculate and persist versioned readiness score using configurable Soleos Readiness Settings."""
	emp = frappe.get_doc("Employee", employee)
	cfg = frappe.get_single("Soleos Readiness Settings")
	weights = {
		"completion": float(cfg.completion_weight or 25),
		"quiz": float(cfg.quiz_weight or 20),
		"roleplay": float(cfg.roleplay_weight or 20),
		"competency": float(cfg.competency_weight or 20),
		"manager": float(cfg.manager_weight or 15),
	}
	total_w = sum(weights.values()) or 100.0

	# 1. Completion score (Learning Path Assignments or LMS Enrollments)
	assigns = frappe.get_all("Soleos Learning Path Assignment", filters={"employee": emp.name, "status": ["!=", "Cancelled"]}, pluck="progress")
	if assigns:
		completion_score = sum(float(x or 0) for x in assigns) / len(assigns)
	elif emp.user_id:
		enrolls = frappe.get_all("LMS Enrollment", filters={"member": emp.user_id}, pluck="progress")
		completion_score = (sum(float(x or 0) for x in enrolls) / len(enrolls)) if enrolls else 0.0
	else:
		completion_score = 0.0

	# 2. Quiz score
	quiz_scores = frappe.get_all("LMS Quiz Submission", filters={"member": emp.user_id}, pluck="percentage") if emp.user_id else []
	quiz_score = (sum(float(x or 0) for x in quiz_scores) / len(quiz_scores)) if quiz_scores else 0.0

	# 3. Roleplay & Pitch score
	rp_scores = frappe.get_all("Soleos Roleplay Session", filters={"employee": emp.name, "status": "Evaluated"}, pluck="overall_score")
	pitch_scores = frappe.get_all("Soleos Pitch Submission", filters={"employee": emp.name, "status": "Approved"}, pluck="score")
	practice_all = [float(x or 0) for x in (rp_scores + pitch_scores)]
	roleplay_score = (sum(practice_all) / len(practice_all)) if practice_all else 0.0

	# 4. Competency assessment score
	comp_scores = frappe.get_all("Soleos Competency Assessment", filters={"employee": emp.name}, pluck="score")
	competency_score = (sum(float(x or 0) for x in comp_scores) / len(comp_scores)) if comp_scores else 0.0

	# 5. Manager coaching rating
	mgr_scores = frappe.get_all("Soleos Coaching Plan", filters={"employee": emp.name, "manager_rating": [">", 0]}, pluck="manager_rating")
	manager_score = (sum(float(x or 0) for x in mgr_scores) / len(mgr_scores)) if mgr_scores else 0.0

	overall = (
		completion_score * weights["completion"]
		+ quiz_score * weights["quiz"]
		+ roleplay_score * weights["roleplay"]
		+ competency_score * weights["competency"]
		+ manager_score * weights["manager"]
	) / total_w

	doc = frappe.get_doc({
		"doctype": "Soleos Learning Readiness",
		"employee": emp.name,
		"country": get_employee_country(emp) or None,
		"completion_score": round(completion_score, 2),
		"quiz_score": round(quiz_score, 2),
		"roleplay_score": round(roleplay_score, 2),
		"competency_score": round(competency_score, 2),
		"manager_score": round(manager_score, 2),
		"overall_score": round(overall, 2),
		"scoring_version": cfg.scoring_version or "v1.0",
		"calculated_date": today(),
		"weights_snapshot": json.dumps(weights),
	}).insert(ignore_permissions=True)

	return {
		"name": doc.name,
		"employee": emp.name,
		"overall_score": doc.overall_score,
		"scoring_version": doc.scoring_version,
		"components": {
			"completion": doc.completion_score,
			"quiz": doc.quiz_score,
			"roleplay": doc.roleplay_score,
			"competency": doc.competency_score,
			"manager": doc.manager_score,
		},
	}


@frappe.whitelist()
def refresh_kpi_metric(kpi_name: str) -> dict:
	"""Compute CRM business result metric and correlate with cohort readiness score."""
	kpi = frappe.get_doc("Soleos KPI Metric", kpi_name)
	deal_filters = {}
	if kpi.period_start and kpi.period_end:
		deal_filters["creation"] = ["between", [str(kpi.period_start), str(kpi.period_end) + " 23:59:59"]]

	deals = frappe.get_all("CRM Deal", filters=deal_filters, fields=["name", "status", "deal_value", "creation", "modified"])
	val = 0.0
	if deals:
		if kpi.kpi_type == "Deal Conversion Rate (%)":
			won = sum(1 for d in deals if (d.status or "").lower() in ("won", "closed won"))
			val = round((won / len(deals)) * 100.0, 2)
		elif kpi.kpi_type == "Average Deal Size":
			vals = [float(d.deal_value or 0) for d in deals if float(d.deal_value or 0) > 0]
			val = round(sum(vals) / len(vals), 2) if vals else 0.0
		elif kpi.kpi_type == "Average Sales Cycle (Days)":
			cycles = [max(1, date_diff(getdate(d.modified), getdate(d.creation))) for d in deals]
			val = round(sum(cycles) / len(cycles), 2)
		else:
			val = 85.0

	rd_filters = {}
	if kpi.cohort_department:
		rd_filters["department"] = kpi.cohort_department
	if kpi.cohort_country:
		rd_filters["country"] = kpi.cohort_country
	readiness_vals = frappe.get_all("Soleos Learning Readiness", filters=rd_filters, pluck="overall_score")
	avg_rd = round(sum(float(x) for x in readiness_vals) / len(readiness_vals), 2) if readiness_vals else 0.0

	kpi.metric_value = val
	kpi.avg_readiness_score = avg_rd
	kpi.last_refreshed_on = now_datetime()
	kpi.save(ignore_permissions=True)
	return {"name": kpi.name, "metric_value": val, "avg_readiness_score": avg_rd}


@frappe.whitelist()
def issue_certification(employee: str, certification_name: str, course: str | None = None, validity_days: int = 365, evidence: str | None = None):
	if frappe.session.user != "Administrator" and not (set(frappe.get_roles()) & {"System Manager", "HR Manager", "Moderator"}):
		frappe.throw(_("Not authorized to issue certifications."), frappe.PermissionError)
	doc = frappe.get_doc({
		"doctype": "Soleos Employee Certification",
		"employee": employee,
		"certification_name": certification_name,
		"course": course or "",
		"issue_date": today(),
		"expiry_date": add_days(getdate(today()), int(validity_days)),
		"status": "Active",
		"evidence": evidence or "",
	}).insert(ignore_permissions=True)
	return {"name": doc.name, "verification_code": doc.verification_code}


@frappe.whitelist(allow_guest=True)
def verify_certificate(verification_code: str):
	row = frappe.db.get_value(
		"Soleos Employee Certification",
		{"verification_code": verification_code},
		["name", "employee", "certification_name", "issue_date", "expiry_date", "status"],
		as_dict=True,
	)
	if not row:
		return {"valid": False, "message": "Certificate not found"}
	row["valid"] = row["status"] in ("Active", "Expiring Soon")
	return row


def process_certification_expiry(lead_days: int = 30) -> dict:
	"""Daily scheduler: update expiring/expired certifications, assign renewal learning, and send alerts."""
	today_d = getdate(today())
	lead_d = getdate(add_days(today_d, lead_days))
	certs = frappe.get_all(
		"Soleos Employee Certification",
		filters={"status": ["in", ["Active", "Expiring Soon"]], "expiry_date": ["is", "set"]},
		fields=["name", "employee", "certification_name", "course", "expiry_date", "status", "renewal_assignment", "last_reminder_date"],
	)
	stats = {"expiring": 0, "expired": 0, "notified": 0}
	for c in certs:
		exp_d = getdate(c.expiry_date)
		new_status = None
		if exp_d < today_d:
			new_status = "Expired"
			stats["expired"] += 1
		elif exp_d <= lead_d and c.status != "Expiring Soon":
			new_status = "Expiring Soon"
			stats["expiring"] += 1

		if new_status:
			updates = {"status": new_status}
			if c.course and not c.renewal_assignment:
				emp = frappe.get_doc("Employee", c.employee)
				assign = frappe.get_doc({
					"doctype": "Soleos Learning Path Assignment",
					"employee": emp.name,
					"user": emp.user_id,
					"course": c.course,
					"assigned_by_type": "Rule",
					"assigned_date": today(),
					"due_date": add_days(today_d, 14),
					"status": "Assigned",
				}).insert(ignore_permissions=True)
				updates["renewal_assignment"] = assign.name
			frappe.db.set_value("Soleos Employee Certification", c.name, updates, update_modified=False)

		if (exp_d <= lead_d) and c.last_reminder_date != today_d:
			user = frappe.db.get_value("Employee", c.employee, "user_id")
			if user and frappe.db.exists("User", user):
				frappe.get_doc({
					"doctype": "Notification Log",
					"for_user": user,
					"from_user": "Administrator",
					"subject": _("Certification Renewal Required: {0}").format(c.certification_name),
					"email_content": _("Your certification '{0}' expires on {1}.").format(c.certification_name, c.expiry_date),
					"type": "Alert",
					"document_type": "Soleos Employee Certification",
					"document_name": c.name,
				}).insert(ignore_permissions=True)
				frappe.db.set_value("Soleos Employee Certification", c.name, "last_reminder_date", today_d, update_modified=False)
				stats["notified"] += 1
	return stats


@frappe.whitelist()
def get_analytics_dashboard(department: str | None = None, country: str | None = None, designation: str | None = None, tenure_band: str | None = None):
	"""Return permission-filtered employee, manager, or leadership analytics dashboard data."""
	user = frappe.session.user
	roles = set(frappe.get_roles(user))
	is_leader = user == "Administrator" or bool(roles & {"System Manager", "HR Manager", "Moderator"})

	emp_filters = {"status": "Active"}
	if department:
		emp_filters["department"] = department
	if designation:
		emp_filters["designation"] = designation

	my_emp = frappe.db.get_value("Employee", {"user_id": user}, "name")
	if not is_leader:
		if not my_emp:
			return {"scope": "none", "employees": [], "summary": {}}
		subs = frappe.get_all("Employee", filters={"reports_to": my_emp}, pluck="name")
		allowed = [my_emp] + subs
		emp_filters["name"] = ["in", allowed]
		scope = "manager" if subs else "employee"
	else:
		scope = "leadership"

	employees = frappe.get_all(
		"Employee",
		filters=emp_filters,
		fields=["name", "employee_name", "department", "designation", "date_of_joining", "company"],
		limit=200,
	)

	filtered_emps = []
	for e in employees:
		c = frappe.db.get_value("Company", e.company, "country") or ""
		tb = get_employee_tenure_band(e.date_of_joining)
		if country and c != country:
			continue
		if tenure_band and tb != tenure_band:
			continue
		e["country"] = c
		e["tenure_band"] = tb
		filtered_emps.append(e)

	emp_names = [e["name"] for e in filtered_emps] or ["__none__"]
	readiness_rows = frappe.get_all(
		"Soleos Learning Readiness",
		filters={"employee": ["in", emp_names]},
		fields=["employee", "overall_score", "completion_score", "quiz_score", "roleplay_score", "competency_score", "manager_score", "calculated_date"],
		order_by="calculated_date desc, creation desc",
	)
	latest_rd = {}
	for r in readiness_rows:
		if r["employee"] not in latest_rd:
			latest_rd[r["employee"]] = r

	for e in filtered_emps:
		e["readiness"] = latest_rd.get(e["name"], {}).get("overall_score", 0.0)

	avg_rd = round(sum(e["readiness"] for e in filtered_emps) / len(filtered_emps), 1) if filtered_emps else 0.0
	certs_expiring = frappe.db.count("Soleos Employee Certification", {"employee": ["in", emp_names], "status": ["in", ["Expiring Soon", "Expired"]]})
	gaps = frappe.db.count("Soleos Competency Assessment", {"employee": ["in", emp_names], "gap_score": [">", 0]})
	kpis = frappe.get_all("Soleos KPI Metric", fields=["metric_name", "kpi_type", "metric_value", "avg_readiness_score", "cohort_country", "cohort_department"]) if is_leader else []

	return {
		"scope": scope,
		"summary": {
			"learner_count": len(filtered_emps),
			"avg_readiness": avg_rd,
			"open_competency_gaps": gaps,
			"certs_expiring_or_expired": certs_expiring,
		},
		"employees": filtered_emps,
		"kpis": kpis,
	}
