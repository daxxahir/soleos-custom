# HRMS Custom

HRMS Customizations App for Soleos — extends and redirects custom functionality, UI, routes, DocTypes, and API overrides into the Frappe `hrms` app without modifying upstream `apps/hrms`.

## How Customizations Redirect to `hrms`

1. **Web / SPA (`/hrms`, `/hr`, `/hrms_custom`)** — `hrms_custom/renderer.py` (`HRMSCustomPageRenderer`) intercepts Frappe HR (`/hrms`, `/hrms/*`) and Roster (`/hr`, `/hr/*`) pages to inject `public/css/hrms_custom.css`, `public/js/hrms_custom.js`, and the SPA router bridge. It also redirects `/hrms_custom` (and unmapped `/hrms_custom/*` paths) to `/hrms`, while routing any slugs registered in `HRMS_CUSTOM_ROUTES` or `REDIRECT_ALIASES` between `hrms` and `hrms_custom`.
2. **Desk UI (`/app/*`, `/desk/hr-setup`)** — `hooks.py` includes `hrms_custom.js` and `hrms_custom.css` in Desk (`app_include_js` / `app_include_css`) and provides `doctype_js` hooks for HR DocTypes (`Employee`, `Leave Application`, `Attendance`, `Expense Claim`, `Salary Slip`).
3. **Server Logic & APIs** — `hooks.py` connects `override_whitelisted_methods`, `override_doctype_class`, `doc_events`, `override_doctype_dashboards`, and `extend_bootinfo` to `hrms_custom/api.py`, `hrms_custom/overrides/`, and `hrms_custom/events.py`.
4. **Schema & Fixtures** — `hrms_custom/setup.py` runs `setup_all()` on `after_install` and `after_migrate` to apply Custom Fields, Property Setters, and Workspaces.
