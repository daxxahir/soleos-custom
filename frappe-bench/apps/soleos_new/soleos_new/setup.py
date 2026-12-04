import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields


def setup_all():
	"""Master setup hook executed after install and after migrate."""
	frappe.logger("soleos_new").info("Running Soleos New setup...")
	if frappe.db.exists("Workspace", "Open Deal"):
		frappe.delete_doc("Workspace", "Open Deal", ignore_permissions=True, force=True)
	setup_custom_fields()
	setup_property_setters()
	setup_print_formats()
	setup_portal_menu()
	frappe.clear_cache()
	frappe.logger("soleos_new").info("Soleos New setup completed.")


def setup_custom_fields():
	"""Link standard ERPNext Buying, Selling, and Payment Entry DocTypes to Open Deal."""
	custom_fields = {
		dt: [
			{
				"fieldname": "custom_open_deal",
				"fieldtype": "Link",
				"label": "Open Deal",
				"options": "Open Deal",
				"insert_after": "company",
				"allow_on_submit": 1,
			}
		]
		for dt in (
			"Quotation",
			"Sales Invoice",
			"Supplier Quotation",
			"Purchase Order",
			"Purchase Invoice",
		)
	}

	custom_fields["Sales Order"] = [
		{
			"fieldname": "custom_open_deal",
			"fieldtype": "Link",
			"label": "Open Deal",
			"options": "Open Deal",
			"insert_after": "company",
			"allow_on_submit": 1,
		},
		{
			"fieldname": "custom_customer_po_attachment",
			"fieldtype": "Attach",
			"label": "Customer PO Attachment",
			"insert_after": "po_date",
			"allow_on_submit": 1,
		},
	]

	custom_fields["Payment Entry"] = [
		{
			"fieldname": "custom_open_deal",
			"fieldtype": "Link",
			"label": "Open Deal",
			"options": "Open Deal",
			"insert_after": "company",
			"allow_on_submit": 1,
		},
		{
			"fieldname": "custom_utr_number",
			"fieldtype": "Data",
			"label": "UTR / Bank Reference Number",
			"insert_after": "reference_no",
			"allow_on_submit": 1,
		},
		{
			"fieldname": "custom_payment_timestamp",
			"fieldtype": "Datetime",
			"label": "Payment Timestamp",
			"insert_after": "reference_date",
			"allow_on_submit": 1,
		},
		{
			"fieldname": "custom_payment_proof",
			"fieldtype": "Attach",
			"label": "Bank Payment Proof",
			"insert_after": "custom_payment_timestamp",
			"allow_on_submit": 1,
		},
		{
			"fieldname": "custom_notify_client_on_utr",
			"fieldtype": "Check",
			"label": "Notify Client on Verified Vendor UTR",
			"default": "1",
			"insert_after": "custom_payment_proof",
			"allow_on_submit": 1,
		},
	]

	create_custom_fields(custom_fields, update=True)


def setup_property_setters():
	"""Create or update Property Setters for Buying and Selling DocTypes."""
	pass


def setup_print_formats():
	"""Create a commercial Proforma Invoice print format for Client Proforma Invoice."""
	pf_name = "Client Proforma Invoice Standard"
	if frappe.db.exists("Print Format", pf_name):
		return

	html = """
<div style="font-family: Arial, sans-serif; color: #1f2937; padding: 16px;">
  <div style="display:flex; justify-content:space-between; border-bottom: 2px solid #111827; padding-bottom: 12px; margin-bottom: 16px;">
    <div>
      <h2 style="margin:0;">PROFORMA INVOICE</h2>
      <div style="font-size:12px; color:#6b7280;">Commercial Document Only &mdash; Not a Substitute for Final Tax Sales Invoice</div>
    </div>
    <div style="text-align:right; font-size:13px;">
      <div><strong>{{ doc.name }}</strong></div>
      <div>Date: {{ frappe.format(doc.posting_date, {"fieldtype": "Date"}) }}</div>
      {% if doc.open_deal %}<div>Open Deal: {{ doc.open_deal }}</div>{% endif %}
    </div>
  </div>
  <div style="margin-bottom: 16px; font-size: 13px;">
    <strong>Billed To:</strong> {{ doc.customer_name or doc.customer }}<br/>
    {% if doc.selected_supplier %}<strong>Approved Vendor:</strong> {{ doc.selected_supplier }}<br/>{% endif %}
  </div>
  {% if doc.items %}
  <table class="table table-bordered" style="width:100%; font-size:12px;">
    <thead>
      <tr>
        <th>Item</th><th>Qty</th><th>Rate</th><th>Amount</th>
      </tr>
    </thead>
    <tbody>
      {% for row in doc.items %}
      <tr>
        <td>{{ row.item_name or row.item_code }}</td>
        <td>{{ row.qty }}</td>
        <td>{{ frappe.format(row.selling_rate, {"fieldtype": "Currency"}) }}</td>
        <td>{{ frappe.format(row.selling_amount, {"fieldtype": "Currency"}) }}</td>
      </tr>
      {% endfor %}
    </tbody>
  </table>
  {% endif %}
  <table class="table table-bordered" style="width:50%; margin-left:auto; font-size:13px;">
    <tr><td>Vendor Cost</td><td style="text-align:right;">{{ frappe.format(doc.vendor_material_cost, {"fieldtype": "Currency"}) }}</td></tr>
    <tr><td>Company Margin</td><td style="text-align:right;">{{ frappe.format(doc.company_margin_amount, {"fieldtype": "Currency"}) }}</td></tr>
    <tr><td>DSC Charges</td><td style="text-align:right;">{{ frappe.format(doc.dsc_charges, {"fieldtype": "Currency"}) }}</td></tr>
    <tr><td>Other Charges</td><td style="text-align:right;">{{ frappe.format(doc.other_charges, {"fieldtype": "Currency"}) }}</td></tr>
    <tr><th>Total Proforma Amount</th><th style="text-align:right;">{{ frappe.format(doc.grand_total, {"fieldtype": "Currency"}) }}</th></tr>
  </table>
  {% if doc.terms %}<div style="margin-top:16px; font-size:12px;"><strong>Terms:</strong><br/>{{ doc.terms }}</div>{% endif %}
</div>
""".strip()

	frappe.get_doc(
		{
			"doctype": "Print Format",
			"name": pf_name,
			"doc_type": "Client Proforma Invoice",
			"module": "Soleos New",
			"standard": "No",
			"custom_format": 1,
			"print_format_type": "Jinja",
			"html": html,
		}
	).insert(ignore_permissions=True)


def setup_portal_menu():
	"""Add My Open Deals to Frappe Portal Settings menu and Customer role home page."""
	if frappe.db.exists("Role", "Customer"):
		current_home = frappe.db.get_value("Role", "Customer", "home_page")
		if current_home != "/customer-deals":
			frappe.db.set_value("Role", "Customer", "home_page", "/customer-deals")

	ps = frappe.get_single("Portal Settings")
	existing = [row.route for row in (ps.menu or [])]
	if "/customer-deals" not in existing:
		ps.append(
			"menu",
			{
				"title": "My Open Deals",
				"route": "/customer-deals",
				"enabled": 1,
				"role": "Customer",
			},
		)
		ps.save(ignore_permissions=True)
