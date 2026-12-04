# Soleos New

Custom Frappe / ERPNext app (`soleos_new`) for implementing Soleos-specific Purchase (Buying) and Selling methods and workflows without modifying upstream `apps/erpnext`.

## Extension Points
- `soleos_new/hooks.py`: `doctype_js`, `doc_events`, `override_doctype_class`, `after_install`, `after_migrate`
- `soleos_new/overrides/buying_selling.py`: `CustomPurchaseOrder`, `CustomSalesOrder`
- `soleos_new/events.py`: Document lifecycle hooks across Buying & Selling DocTypes
- `soleos_new/api.py`: Whitelisted APIs for custom Buying & Selling operations
- `soleos_new/setup.py`: Custom Fields & Property Setters applied via `migrate`
- `soleos_new/public/js/doctype/`: Client scripts for Purchase & Selling forms
