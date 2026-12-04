app_name = "soleos_new"
app_title = "Soleos New"
app_publisher = "Soleos"
app_description = "Soleos Custom App for Purchase and Selling Workflows"
app_email = "admin@soleosenergy.com"
app_license = "mit"
required_apps = ["frappe", "erpnext"]

after_install = ["soleos_new.setup.setup_all"]
after_migrate = ["soleos_new.setup.setup_all"]
get_website_user_home_page = "soleos_new.services.customer_portal_service.get_website_user_home_page"
website_route_rules = [
	{"from_route": "/customer-deals", "to_route": "customer_deals"},
]

app_include_js = [
	"/assets/soleos_new/js/soleos_new.js",
]
app_include_css = [
	"/assets/soleos_new/css/soleos_new.css",
]

doctype_js = {
	"Material Request": "public/js/doctype/material_request.js",
	"Supplier Quotation": "public/js/doctype/supplier_quotation.js",
	"Purchase Order": "public/js/doctype/purchase_order.js",
	"Purchase Invoice": "public/js/doctype/purchase_invoice.js",
	"Quotation": "public/js/doctype/quotation.js",
	"Sales Order": "public/js/doctype/sales_order.js",
	"Delivery Note": "public/js/doctype/delivery_note.js",
	"Sales Invoice": "public/js/doctype/sales_invoice.js",
	"Payment Entry": "public/js/doctype/payment_entry.js",
}

override_doctype_class = {
	"Purchase Order": "soleos_new.overrides.buying_selling.CustomPurchaseOrder",
	"Sales Order": "soleos_new.overrides.buying_selling.CustomSalesOrder",
}

_BUYING_DOCTYPES = (
	"Material Request",
	"Supplier Quotation",
	"Purchase Order",
	"Purchase Invoice",
)

_SELLING_DOCTYPES = (
	"Quotation",
	"Sales Order",
	"Delivery Note",
	"Sales Invoice",
)

doc_events = {
	**{
		dt: {
			"on_update": "soleos_new.events.on_buying_update",
			"on_submit": "soleos_new.events.on_buying_submit",
			"on_cancel": "soleos_new.events.on_buying_cancel",
		}
		for dt in _BUYING_DOCTYPES
	},
	**{
		dt: {
			"on_update": "soleos_new.events.on_selling_update",
			"on_submit": "soleos_new.events.on_selling_submit",
			"on_cancel": "soleos_new.events.on_selling_cancel",
		}
		for dt in _SELLING_DOCTYPES
	},
	"Payment Entry": {
		"on_submit": "soleos_new.events.on_payment_submit",
		"on_cancel": "soleos_new.events.on_payment_cancel",
	},
}
