import json
import os

settings = json.loads(os.environ["SETUP_SETTINGS"])
admin = env.ref("base.user_admin")
admin.write({
    "login": settings["admin_email"],
    "password": os.environ["SETUP_PASSWORD"],
    "lang": settings["language"],
    "tz": settings["tz"],
})
if "@" in settings["admin_email"]:
    admin.partner_id.email = settings["admin_email"]

# Community only shows "Invoicing" by default: enable the full accounting menus
admin.write({"groups_id": [(4, env.ref("account.group_account_user").id),
                           (4, env.ref("account.group_account_manager").id)]})

# wkhtmltopdf runs inside the container: without this, PDFs lose their styles
# when the published port is not 8069
env["ir.config_parameter"].set_param("report.url", "http://127.0.0.1:8069")

company = env.ref("base.main_company")
# a chart can only be swapped while there are no journal entries,
# which is the case during installation
chart = "us_gaap" if "usgaap" in settings["packs"] else "generic_coa"
if company.chart_template != chart:
    env["account.chart.template"].try_loading(chart, company=company, install_demo=False)
env.cr.commit()
print("Chart of accounts:", company.chart_template)
print("SETUP_OK")
