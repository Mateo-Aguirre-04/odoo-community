"""Resource detection and memory based sizing."""
import math
import os
import re
import shutil

MB = 1024 * 1024
MIN_MEMORY_MB = 1536


def _read(path):
    try:
        with open(path) as f:
            return f.read().strip()
    except OSError:
        return None


def detect(data_dir="/var/lib/odoo"):
    """Resources visible to the container (on Docker Desktop, those of its VM)."""
    ram = None
    for line in (_read("/proc/meminfo") or "").splitlines():
        if line.startswith("MemTotal:"):
            ram = int(line.split()[1]) // 1024
    for path in ("/sys/fs/cgroup/memory.max", "/sys/fs/cgroup/memory/memory.limit_in_bytes"):
        value = _read(path)
        if value and value.isdigit():
            limit = int(value) // MB
            ram = min(ram, limit) if ram else limit

    try:
        cpus = len(os.sched_getaffinity(0))
    except AttributeError:
        cpus = os.cpu_count() or 1
    quota = (_read("/sys/fs/cgroup/cpu.max") or "").split()
    if len(quota) == 2 and quota[0].isdigit():
        cpus = min(cpus, max(1, math.ceil(int(quota[0]) / int(quota[1]))))

    disk = shutil.disk_usage(data_dir if os.path.isdir(data_dir) else "/")
    return {
        "ram_mb": ram or 4096,
        "cpus": cpus,
        "disk_free_gb": round(disk.free / 1024 ** 3, 1),
        "disk_total_gb": round(disk.total / 1024 ** 3, 1),
    }


def parse_memory(text):
    """'4g', '4GB', '4096m' or '4096' (MB) -> MB."""
    match = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*([gGmM]?)[bB]?\s*", str(text))
    if not match:
        raise ValueError("Invalid MEMORY value: %r (examples: 4g, 4096m)" % text)
    number, unit = float(match.group(1)), match.group(2).lower()
    return int(number * 1024) if unit == "g" else int(number)


def _clamp(value, low, high):
    return int(max(low, min(value, high)))


def suggest_memory(ram_mb):
    """Memory to give Odoo + PostgreSQL, leaving headroom for everything else."""
    share = 0.75 if ram_mb >= 4096 else 0.8
    value = int(ram_mb * share) // 256 * 256
    return _clamp(value, min(MIN_MEMORY_MB, ram_mb), 16384)


def suggest_backup_days(disk_free_gb):
    if disk_free_gb < 10:
        return 3
    return 7 if disk_free_gb < 30 else 14


def compute(memory_mb, cpus):
    """Split memory_mb (total for Odoo + PostgreSQL)."""
    shared_buffers = _clamp(memory_mb * 0.12, 128, 2048)
    postgres = {
        "shared_buffers": "%dMB" % shared_buffers,
        "effective_cache_size": "%dMB" % _clamp(memory_mb * 0.35, 256, 12288),
        "work_mem": "%dMB" % _clamp(memory_mb / 400, 4, 32),
        "maintenance_work_mem": "%dMB" % _clamp(memory_mb * 0.04, 64, 512),
        "max_connections": "100",
    }
    postgres_mb = shared_buffers + 200
    odoo_mb = max(memory_mb - postgres_mb - 150, 512)

    soft = 768 if odoo_mb < 4000 else 1024 if odoo_mb < 10000 else 1536
    # one extra process is reserved for scheduled jobs (cron)
    workers = min(int(odoo_mb // (soft * 1.25)) - 1, 2 * cpus + 1, 24)
    if workers < 2:
        workers = 0
        soft = int(odoo_mb * 0.8)
        hard = int(odoo_mb * 0.95)
    else:
        hard = int(soft * 1.25)

    if memory_mb < 3072:
        profile = "Minimal"
    elif memory_mb < 6144:
        profile = "Basic"
    elif memory_mb < 12288:
        profile = "Standard"
    else:
        profile = "Large"

    return {
        "memory_mb": memory_mb,
        "profile": profile,
        "users": "%d" % (workers * 6) if workers else "1 to 3",
        "workers": workers,
        "soft_mb": soft,
        "hard_mb": hard,
        "postgres_mb": postgres_mb,
        "postgres": postgres,
        "odoo": {
            "workers": workers,
            "max_cron_threads": 1,
            "limit_memory_soft": soft * MB,
            "limit_memory_hard": hard * MB,
            "limit_time_cpu": 600,
            "limit_time_real": 1200,
            "limit_request": 8192,
            "db_maxconn": 16 if workers else 48,
        },
    }


def warnings(detected, memory_mb):
    result = []
    if memory_mb < MIN_MEMORY_MB:
        result.append("Below 1.5 GB Odoo will be unstable.")
    if memory_mb > detected["ram_mb"]:
        result.append("You are assigning more memory than is available.")
    if detected["disk_free_gb"] < 5:
        result.append("Less than 5 GB of free disk: free some space before real use.")
    return result
