"""Entry point: setup wizard on the first run, then start Odoo directly."""
import os
import secrets
import sys

import core
import plan
import wizard


def headless_settings():
    """Unattended installation, used when MEMORY is set."""
    password = os.environ.get("ODOO_ADMIN_PASSWORD")
    if not password:
        password = secrets.token_urlsafe(12)
        core.log("Generated administrator password: %s  (change it after signing in)" % password)
    detected = plan.detect()
    return core.validate({
        "admin_email": os.environ.get("ODOO_ADMIN_EMAIL") or "admin",
        "admin_password": password,
        "company_name": os.environ.get("COMPANY_NAME") or "My Company",
        "packs": core.parse_packs(os.environ.get("ODOO_PACKS")),
        "memory_mb": plan.parse_memory(os.environ["MEMORY"]),
        "backup_keep_days": plan.suggest_backup_days(detected["disk_free_gb"]),
    })


def main():
    settings = core.load_settings()
    if settings is None and os.environ.get("MEMORY"):
        settings, password = headless_settings()
        core.save_new(settings, password)

    if settings is None:
        wizard.run()  # saves the settings and initialises the database
    else:
        if os.environ.get("MEMORY"):
            settings["memory_mb"] = plan.parse_memory(os.environ["MEMORY"])
            core.save_settings(settings)
        core.apply(settings)
        if not core.is_initialized():
            # a previous installation did not finish: the wizard lets you retry
            wizard.run(resume=settings)

    core.wait_for_db()
    core.log("Starting Odoo...")
    sys.stdout.flush()
    os.execvp("odoo", ["odoo", "-c", core.CONF])


if __name__ == "__main__":
    main()
