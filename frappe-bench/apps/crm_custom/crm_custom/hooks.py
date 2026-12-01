app_name = "crm_custom"
app_title = "CRM Custom"
app_publisher = "Soleos"
app_description = "CRM Customizations App for Soleos"
app_email = "admin@soleosenergy.com"
app_license = "mit"

# Migration / Setup Hooks
after_migrate = ["crm_custom.setup.setup_all"]
after_install = ["crm_custom.setup.setup_all"]

# Document Events
doc_events = {
    "CRM Deal": {
        "before_validate": "crm_custom.setup.validate_deal",
    },
}

# Whitelisted Method Overrides
override_whitelisted_methods = {
    "crm.api.doc.get_data": "crm_custom.api.get_crm_data_override",
}

# Page Renderer Hook to inject CRM Custom extensions into the Frappe CRM SPA
page_renderer = [
    "crm_custom.renderer.CRMCustomPageRenderer",
]
