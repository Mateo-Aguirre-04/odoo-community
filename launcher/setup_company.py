import json
import os

settings = json.loads(os.environ["SETUP_SETTINGS"])
company = env.ref("base.main_company")
usd = env.ref("base.USD")
usd.active = True
company.write({
    "name": settings["company_name"],
    "country_id": env.ref("base.us").id,
    "currency_id": usd.id,
})
env.cr.commit()
print("SETUP_OK")
