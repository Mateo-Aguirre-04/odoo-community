"""Persistent settings and database initialisation."""
import collections
import json
import os
import re
import secrets
import subprocess
import time

import plan

SHARED = "/shared"
SETTINGS = SHARED + "/settings.json"
CONF = SHARED + "/odoo.conf"
PENDING = SHARED + "/pending_admin"
INITIALIZED = SHARED + "/initialized"

LOG = collections.deque(maxlen=300)

LANGUAGES = {"en_US": "English (US)", "es_MX": "Español (México)",
             "es_419": "Español (Latinoamérica)", "es_ES": "Español (España)"}

# Module packs offered by the wizard
PACKS = {
    "reconcile": {
        "label": "Bank reconciliation",
        "modules": ["account_statement_base", "account_reconcile_oca"],
        "default": True,
    },
    "statements": {
        "label": "Bank statement import from files (OFX, CAMT, CSV/Excel)",
        "modules": ["account_statement_import_file_reconcile_oca", "account_statement_import_ofx",
                    "account_statement_import_camt", "account_statement_import_sheet_file"],
        "default": True,
    },
    "reports": {
        "label": "Reports: general ledger, trial balance, aging, partner statements, P&L and balance sheet",
        "modules": ["account_financial_report", "account_tax_balance", "partner_statement",
                    "mis_builder", "mis_template_financial_report", "l10n_us_mis_financial_report"],
        "default": True,
    },
    "usgaap": {
        "label": "US GAAP sample chart of accounts (unchecked = Odoo generic US chart)",
        # not l10n_us_gaap_mis_report: on Odoo 18 its statements return wrong figures
        "modules": ["l10n_us_gaap"],
        "default": True,
    },
    "assets": {
        "label": "Fixed assets, fiscal years, period locking and journal entry templates",
        "modules": ["account_asset_management", "account_fiscal_year",
                    "account_lock_date_update", "account_move_template"],
        "default": True,
    },
    "us_extras": {
        "label": "US extras: check register and 1099",
        "modules": ["account_check_printing", "l10n_us_form_1099"],
        "default": True,
    },
    "ach": {
        "label": "ACH (NACHA) files for vendor payments and customer debits",
        "modules": ["account_banking_ach_credit_transfer", "account_banking_ach_direct_debit"],
        "default": True,
    },
    "sales_tax": {
        "label": "US sales tax engine with your own rate table (also installs Sales)",
        "modules": ["l10n_us_sales_tax_engine", "l10n_us_sales_tax_engine_origin_sourcing"],
        "default": False,
    },
    "sales": {
        "label": "Sales and Purchase apps",
        "modules": ["sale_management", "purchase"],
        "default": False,
    },
}


def log(message):
    LOG.append(message)
    print(message, flush=True)


def _write(path, text, mode=0o644):
    tmp = path + ".tmp"
    with open(tmp, "w", newline="\n") as f:
        f.write(text)
    os.chmod(tmp, mode)
    os.replace(tmp, path)


def default_packs():
    return [key for key, pack in PACKS.items() if pack["default"]]


def parse_packs(text):
    """ODOO_PACKS: empty = defaults, 'all', or a comma separated list."""
    if not text:
        return default_packs()
    if text.strip() == "all":
        return list(PACKS)
    keys = [key.strip() for key in text.split(",") if key.strip()]
    unknown = [key for key in keys if key not in PACKS]
    if unknown:
        raise ValueError("Unknown pack(s) %s. Valid: %s" % (", ".join(unknown), ", ".join(PACKS)))
    return keys


def validate(data):
    """Return (settings, admin_password) or raise ValueError."""
    db_name = str(data.get("db_name") or "odoo").strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", db_name) or db_name == "postgres":
        raise ValueError("Invalid database name (letters, digits, - and _ only).")
    email = str(data.get("admin_email") or "").strip()
    password = str(data.get("admin_password") or "")
    if not email:
        raise ValueError("The administrator login or email is required.")
    if len(password) < 8:
        raise ValueError("The password must have at least 8 characters.")
    memory_mb = int(data.get("memory_mb") or 0)
    if memory_mb < 1024:
        raise ValueError("Assign at least 1024 MB of memory.")
    lang = data.get("language") or "en_US"
    if lang not in LANGUAGES:
        raise ValueError("Language not available.")
    packs = data.get("packs")
    if packs is None:
        packs = default_packs()
    tz = str(data.get("tz") or "America/New_York")
    if not re.fullmatch(r"[A-Za-z0-9_+\-/]{1,60}", tz):
        tz = "America/New_York"
    master = str(data.get("master_password") or "") or secrets.token_urlsafe(16)
    if "\n" in master or "\r" in master:
        raise ValueError("Invalid master password.")
    return {
        "db_name": db_name,
        "admin_email": email,
        "company_name": str(data.get("company_name") or "My Company").strip()[:100],
        "language": lang,
        "tz": tz,
        "memory_mb": memory_mb,
        "packs": [p for p in packs if p in PACKS],
        "master_password": master,
        "backup_enabled": bool(data.get("backup_enabled", True)),
        "backup_keep_days": max(1, min(int(data.get("backup_keep_days") or 7), 365)),
        "backup_hour_utc": int(data.get("backup_hour_utc", 8)) % 24,
    }, password


def load_settings():
    try:
        with open(SETTINGS) as f:
            return json.load(f)
    except OSError:
        return None


def save_settings(settings):
    _write(SETTINGS, json.dumps(settings, indent=2), 0o600)


def save_new(settings, password):
    _write(PENDING, password, 0o600)
    save_settings(settings)
    apply(settings)


def is_initialized():
    return os.path.exists(INITIALIZED)


def addons_path():
    paths = ["/usr/lib/python3/dist-packages/odoo/addons"]
    paths += sorted(e.path for e in os.scandir("/mnt/oca") if e.is_dir())
    return ",".join(paths)


def apply(settings):
    """Write odoo.conf plus the PostgreSQL, backup and HTTPS proxy settings."""
    computed = plan.compute(settings["memory_mb"], plan.detect()["cpus"])
    options = {
        "db_host": "db",
        "db_port": 5432,
        "db_user": "odoo",
        "db_password": os.environ.get("DB_PASSWORD", "odoo"),
        "db_name": settings["db_name"],
        "dbfilter": "^%s$" % settings["db_name"],
        "list_db": False,
        "admin_passwd": settings["master_password"],
        "addons_path": addons_path(),
        "data_dir": "/var/lib/odoo",
        "without_demo": "all",
        # trust X-Forwarded-* headers only when the HTTPS proxy is enabled
        "proxy_mode": "https" in os.environ.get("COMPOSE_PROFILES", ""),
    }
    options.update(computed["odoo"])
    _write(CONF, "[options]\n" + "".join("%s = %s\n" % item for item in options.items()), 0o600)
    _write(SHARED + "/postgres.args",
           " ".join("-c %s=%s" % item for item in computed["postgres"].items()) + "\n")
    _write(SHARED + "/backup.env", "DB_NAME=%s\nENABLED=%d\nKEEP_DAYS=%d\nHOUR_UTC=%d\n" % (
        settings["db_name"], settings["backup_enabled"],
        settings["backup_keep_days"], settings["backup_hour_utc"]))
    # with several workers, websockets are served by a separate process on port 8072
    _write(SHARED + "/websocket_upstream", "odoo:%d\n" % (8072 if computed["workers"] else 8069))
    _write(SHARED + "/ready", "")
    log("Profile %s: %d MB, workers=%d" % (
        computed["profile"], computed["memory_mb"], computed["workers"]))


def wait_for_db(timeout=300):
    import psycopg2
    deadline = time.time() + timeout
    while True:
        try:
            psycopg2.connect(host="db", user="odoo", dbname="postgres",
                             password=os.environ.get("DB_PASSWORD", "odoo")).close()
            return
        except psycopg2.OperationalError as error:
            if time.time() > deadline:
                raise RuntimeError("PostgreSQL is not responding: %s" % error)
            time.sleep(2)


def _run(args):
    process = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    for line in process.stdout:
        log(line.rstrip())
    if process.wait():
        raise RuntimeError("Odoo exited with an error (code %d)." % process.returncode)


def _shell(script, settings, password=""):
    env = dict(os.environ, SETUP_SETTINGS=json.dumps(settings), SETUP_PASSWORD=password)
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), script)
    with open(path) as f:
        source = f.read()
    process = subprocess.run(["odoo", "shell", "-c", CONF, "-d", settings["db_name"], "--no-http"],
                             input=source, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             text=True, env=env)
    for line in process.stdout.splitlines():
        log(line)
    # the Odoo shell does not exit non-zero on errors, so require the final marker
    if process.returncode or "SETUP_OK" not in process.stdout:
        raise RuntimeError("Setup step %s failed." % script)


STEPS = ["Waiting for PostgreSQL", "Creating the database", "Configuring the company",
         "Installing accounting and modules (several minutes)", "Creating the administrator user"]


def initialize(settings, set_step):
    with open(PENDING) as f:
        password = f.read()
    base = ["odoo", "-c", CONF, "-d", settings["db_name"], "--stop-after-init", "--no-http"]

    set_step(0)
    wait_for_db()
    set_step(1)
    _run(base + ["-i", "base", "--load-language", settings["language"]])
    # the country must be set before installing 'account' so the US chart is loaded
    set_step(2)
    _shell("setup_company.py", settings)
    set_step(3)
    modules = ["account", "l10n_us", "contacts"]
    for key in settings["packs"]:
        modules += PACKS[key]["modules"]
    _run(base + ["-i", ",".join(modules)])
    set_step(4)
    _shell("setup_admin.py", settings, password)

    _write(INITIALIZED, "")
    os.remove(PENDING)
    set_step(5)
    log("Installation finished.")
