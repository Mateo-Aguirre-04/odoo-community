FROM odoo:18.0

USER root

# OCA modules, pinned by commit (see oca-repos.lock)
COPY oca-repos.lock /tmp/oca-repos.lock
RUN set -e; mkdir -p /mnt/oca; \
    grep -vE '^\s*(#|$)' /tmp/oca-repos.lock | tr -d '\r' | while read -r repo sha; do \
        curl -fsSL "https://github.com/OCA/$repo/archive/$sha.tar.gz" | tar -xz -C /mnt/oca; \
        mv "/mnt/oca/$repo-$sha" "/mnt/oca/$repo"; \
    done

# Python dependencies of the modules we install
RUN pip3 install --no-cache-dir --break-system-packages ofxparse xlrd openpyxl openupgradelib python-stdnum ach unidecode

COPY launcher /opt/launcher
RUN mkdir -p /shared && chown odoo:odoo /shared

USER odoo
ENTRYPOINT ["python3", "/opt/launcher/launcher.py"]
CMD []
