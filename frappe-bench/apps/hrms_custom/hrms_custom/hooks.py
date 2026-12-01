app_name = "hrms_custom"
app_title = "HRMS Custom"
app_publisher = "Soleos"
app_description = "HRMS Customizations App for Soleos"
app_email = "admin@soleosenergy.com"
app_license = "mit"

# Migration / Setup Hooks
after_install = ["hrms_custom.setup.setup_all"]
after_migrate = ["hrms_custom.setup.setup_all"]

# Extend Bootinfo for both Desk and HRMS SPA
extend_bootinfo = "hrms_custom.api.extend_bootinfo"

# Desk Assets (loaded in Frappe Desk /app/* and /desk/hr-setup)
app_include_js = [
	"/assets/hrms_custom/js/hrms_custom.js",
]
app_include_css = [
	"/assets/hrms_custom/css/hrms_custom.css",
]

# DocType Client Scripts (redirect/extend HR DocType forms in Desk)
doctype_js = {
	"Employee": "public/js/doctype/employee.js",
	"Leave Application": "public/js/doctype/leave_application.js",
	"Attendance": "public/js/doctype/attendance.js",
	"Expense Claim": "public/js/doctype/expense_claim.js",
	"Salary Slip": "public/js/doctype/salary_slip.js",
}

# DocType Class Overrides (subclasses hrms controllers so upstream behavior is preserved)
override_doctype_class = {
	"Employee": "hrms_custom.overrides.employee_master.CustomEmployeeMaster",
}

# Document Events
doc_events = {
	"Employee": {
		"validate": "hrms_custom.events.on_employee_validate",
	},
	"Leave Application": {
		"validate": "hrms_custom.events.on_leave_application_validate",
	},
	"Attendance": {
		"validate": "hrms_custom.events.on_attendance_validate",
	},
	"Expense Claim": {
		"validate": "hrms_custom.events.on_expense_claim_validate",
	},
	"Salary Slip": {
		"validate": "hrms_custom.events.on_salary_slip_validate",
	},
}

# Whitelisted Method Overrides (redirect hrms.api.* calls through hrms_custom.api.*)
override_whitelisted_methods = {
	"hrms.api.get_current_user_info": "hrms_custom.api.get_current_user_info",
	"hrms.api.get_current_employee_info": "hrms_custom.api.get_current_employee_info",
}

# DocType Dashboard Overrides
override_doctype_dashboards = {
	"Employee": "hrms_custom.overrides.dashboard_overrides.get_dashboard_for_employee",
}

# Page Renderer Hook to inject HRMS Custom assets/router bridge into Frappe HR (/hrms, /hr)
# and redirect /hrms_custom/* routes cleanly to/from Frappe HRMS.
page_renderer = [
	"hrms_custom.renderer.HRMSCustomPageRenderer",
]

# Redirect base /hrms_custom and /hrms-custom slugs directly into Frappe HRMS SPA
website_redirects = [
	{"source": "/hrms_custom", "target": "/hrms", "redirect_http_status": 302},
	{"source": "/hrms-custom", "target": "/hrms", "redirect_http_status": 302},
]
