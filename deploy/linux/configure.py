#!/usr/bin/env python3
"""Validate the central framework config and render deployment artifacts."""
import argparse
import hashlib
import html
import ipaddress
import json
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE_KEYS = {
    "site_title", "modules", "gateway_host", "gateway_port", "gateway_allowed_cidrs",
    "gateway_tls_certificate", "gateway_tls_key", "gateway_password_file",
    "frontend_release_root", "frontend_current",
}
APP_KEYS = {"id", "name", "description", "host", "port", "service_name", "release_root"}
SANGER_KEYS = {"projects_dir", "deploy_projects_dir", "allowed_cidrs", "cors_origins", "max_body_size"}
INVENTORY_KEYS = {"postgres_host", "postgres_port", "postgres_user", "postgres_database", "frontend_max_cell_length"}
INVENTORY_COLUMN_KEYS = {"visible_columns_canonical_items", "visible_columns_consumables",
                         "visible_columns_kits", "visible_columns_equipment"}
PORTAL_KEYS = {"postgres_host", "postgres_port", "postgres_database", "postgres_admin_user",
               "postgres_public_user", "asset_dir", "admin_token_file", "cors_origins", "max_body_size"}
PRIMER_KEYS = {"reference_fasta", "genome_build", "max_template_bases", "max_body_size"}
INTRANET_NETWORKS = tuple(ipaddress.ip_network(value) for value in (
    "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "100.64.0.0/10",
))


def flat(path):
    values = {}
    for number, raw in enumerate(Path(path).read_text().splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        key, colon, value = line.partition(":")
        if not colon or not re.fullmatch(r"[a-z][a-z0-9_]*", key) or key in values:
            raise ValueError(f"{path}:{number}: invalid field")
        values[key] = value.strip().strip("\"'")
    return values


def absolute(value):
    path = Path(value)
    if not path.is_absolute() or ".." in path.parts or not re.fullmatch(r"[/A-Za-z0-9_.-]+", value):
        raise ValueError(f"Invalid absolute path: {value}")
    return value


def port(value, name):
    result = int(value)
    if not 1 <= result <= 65535:
        raise ValueError(f"{name} must be between 1 and 65535")
    return str(result)


def suite_values(path=None):
    path = path or ROOT / "configs/framework.yaml"
    raw = flat(path)
    ids = [item.strip() for item in raw.get("modules", "").split(",") if item.strip()]
    if not ids or len(ids) != len(set(ids)) or any(not re.fullmatch(r"[a-z][a-z0-9_]*", item) for item in ids):
        raise ValueError("Specify unique valid module IDs")
    unknown = set(raw) - BASE_KEYS
    if unknown:
        raise ValueError(f"Unknown framework fields: {sorted(unknown)}")
    gateway_host = raw["gateway_host"]
    gateway_address = ipaddress.ip_address(gateway_host)
    if gateway_address.version != 4 or not any(gateway_address in network for network in INTRANET_NETWORKS):
        raise ValueError("gateway_host must be an intranet IPv4 address")
    gateway_port = port(raw["gateway_port"], "gateway_port")
    networks = [item.strip() for item in raw["gateway_allowed_cidrs"].split(",") if item.strip()]
    if not networks:
        raise ValueError("Specify at least one gateway_allowed_cidrs network")
    for network in networks:
        parsed = ipaddress.ip_network(network, strict=False)
        if parsed.version != 4 or not any(parsed.subnet_of(private) for private in INTRANET_NETWORKS):
            raise ValueError("gateway_allowed_cidrs must contain only intranet IPv4 networks")
    if not any(gateway_address in ipaddress.ip_network(network, strict=False) for network in networks):
        raise ValueError("gateway_host must belong to a gateway_allowed_cidrs network")
    tls_certificate = raw.get("gateway_tls_certificate", "")
    tls_key = raw.get("gateway_tls_key", "")
    password_file = raw.get("gateway_password_file", "")
    if bool(tls_certificate) != bool(tls_key):
        raise ValueError("Set both gateway TLS certificate and key")
    for tls_path in (tls_certificate, tls_key, password_file):
        if tls_path:
            absolute(tls_path)
    if password_file and not tls_certificate:
        raise ValueError("Gateway password protection requires HTTPS")
    frontend_root = absolute(raw.get("frontend_release_root", "/opt/bmra/frontend/releases"))
    frontend_current = absolute(raw.get("frontend_current", "/opt/bmra/frontend/current"))
    if not frontend_root.startswith("/opt/bmra/frontend/") or not frontend_root.endswith("/releases") or frontend_current != frontend_root.removesuffix("/releases") + "/current":
        raise ValueError("Frontend release paths must share an /opt/bmra/frontend parent")
    apps = {}
    sockets = set()
    for id in ids:
        app_path = Path(path).parent / "apps" / f"{id}.yaml"
        values = flat(app_path)
        allowed_app = APP_KEYS | (SANGER_KEYS if id == "sanger" else set()) | ((INVENTORY_KEYS | INVENTORY_COLUMN_KEYS) if id == "inventory" else set()) | (PORTAL_KEYS if id == "student_portal" else set()) | (PRIMER_KEYS if id == "primer_design" else set())
        unknown_app = set(values) - allowed_app
        if unknown_app:
            raise ValueError(f"Unknown {id} fields: {sorted(unknown_app)}")
        missing = APP_KEYS - values.keys()
        if missing:
            raise ValueError(f"Missing {id} fields: {sorted(missing)}")
        if values.get("id") != id:
            raise ValueError(f"App config id must equal {id}")
        if not values.get("name"):
            raise ValueError(f"Missing {id} name")
        if values.get("host") != "127.0.0.1":
            raise ValueError(f"{id} host must be 127.0.0.1")
        values["port"] = port(values["port"], f"{id}_port")
        if not re.fullmatch(r"bmra-[a-z0-9-]+", values.get("service_name", "")):
            raise ValueError(f"Invalid {id} service_name")
        release = absolute(values["release_root"])
        if not release.startswith(f"/opt/bmra/apps/{id}/") or not release.endswith("/releases"):
            raise ValueError(f"Invalid {id} release_root")
        values["release_root"] = release
        values["api_prefix"] = f"/api/{id}/v1"
        values["ui_prefix"] = f"/apps/{id}/"
        if (values["host"], values["port"]) in sockets:
            raise ValueError("Duplicate backend listeners")
        sockets.add((values["host"], values["port"]))
        if not (ROOT / f"apps/{id}/frontend/module.html").is_file():
            raise ValueError(f"Incomplete frontend module: {id}")
        if id == "sanger":
            missing_sanger = SANGER_KEYS - values.keys() - {"cors_origins"}
            if missing_sanger:
                raise ValueError(f"Missing sanger fields: {sorted(missing_sanger)}")
            values["deploy_projects_dir"] = absolute(values["deploy_projects_dir"])
            if not values["deploy_projects_dir"].startswith("/srv/bmra/data/sanger/"):
                raise ValueError("Sanger deploy_projects_dir must be app owned")
            cidrs = values.get("allowed_cidrs", "")
            if not cidrs:
                raise ValueError("Sanger allowed_cidrs is required")
            for cidr in cidrs.split(","):
                ipaddress.ip_network(cidr.strip(), strict=False)
            if not re.fullmatch(r"[1-9][0-9]*[kKmM]", values.get("max_body_size", "")):
                raise ValueError("Invalid sanger_max_body_size")
        if id == "inventory":
            missing_inventory = (INVENTORY_KEYS | INVENTORY_COLUMN_KEYS) - values.keys()
            if missing_inventory:
                raise ValueError(f"Missing inventory fields: {sorted(missing_inventory)}")
            ipaddress.ip_address(values["postgres_host"])
            values["postgres_port"] = port(values["postgres_port"], "postgres_port")
            for key in ("postgres_user", "postgres_database"):
                if not re.fullmatch(r"[a-z_][a-z0-9_]*", values[key]):
                    raise ValueError(f"Invalid {key}")
            if not re.fullmatch(r"[1-9][0-9]*", values["frontend_max_cell_length"]) or int(values["frontend_max_cell_length"]) > 10000:
                raise ValueError("frontend_max_cell_length must be between 1 and 10000")
            for key in INVENTORY_COLUMN_KEYS:
                try:
                    columns = json.loads(values[key])
                except json.JSONDecodeError as error:
                    raise ValueError(f"Invalid {key}") from error
                if (not isinstance(columns, list) or not columns
                        or any(not isinstance(column, str) or not re.fullmatch(r"[a-z][a-z0-9_]*", column) for column in columns)
                        or len(columns) != len(set(columns))):
                    raise ValueError(f"Invalid {key}")
        if id == "student_portal":
            missing_portal = PORTAL_KEYS - values.keys()
            if missing_portal:
                raise ValueError(f"Missing student_portal fields: {sorted(missing_portal)}")
            ipaddress.ip_address(values["postgres_host"])
            values["postgres_port"] = port(values["postgres_port"], "postgres_port")
            for key in ("postgres_database", "postgres_admin_user", "postgres_public_user"):
                if not re.fullmatch(r"[a-z_][a-z0-9_]*", values[key]):
                    raise ValueError(f"Invalid {key}")
            if values["postgres_admin_user"] == values["postgres_public_user"]:
                raise ValueError("Portal database roles must differ")
            for key in ("asset_dir", "admin_token_file"):
                absolute(values[key])
            if not values["asset_dir"].startswith("/srv/bmra/data/student_portal/"):
                raise ValueError("Portal assets must be app owned")
            if not re.fullmatch(r"[1-9][0-9]*[kKmM]", values["max_body_size"]):
                raise ValueError("Invalid portal max_body_size")
        if id == "primer_design":
            missing_primer = PRIMER_KEYS - values.keys()
            if missing_primer:
                raise ValueError(f"Missing primer_design fields: {sorted(missing_primer)}")
            absolute(values["reference_fasta"])
            if not re.fullmatch(r"[A-Za-z0-9_.-]+", values["genome_build"]):
                raise ValueError("Invalid primer_design genome_build")
            if not re.fullmatch(r"[1-9][0-9]*", values["max_template_bases"]) or int(values["max_template_bases"]) > 100000:
                raise ValueError("Invalid primer_design max_template_bases")
            if not re.fullmatch(r"[1-9][0-9]*[kKmM]", values["max_body_size"]):
                raise ValueError("Invalid primer_design max_body_size")
        apps[id] = values
    if (gateway_host, gateway_port) in sockets:
        raise ValueError("Gateway and backend cannot use the same listener")
    return raw, apps, frontend_root, frontend_current


def build(target):
    suite, apps, _, _ = suite_values()
    target.mkdir(parents=True, exist_ok=False)
    shutil.copytree(ROOT / "apps/hub/frontend", target, dirs_exist_ok=True)
    shutil.copytree(ROOT / "packages/bmra_ui/frontend/assets", target / "shared")
    modules = {}
    for id, app in apps.items():
        shutil.copytree(ROOT / f"apps/{id}/frontend", target / f"apps/{id}")
        modules[id] = {key: app[key] for key in ("name", "description", "ui_prefix", "api_prefix")}
        logo = ROOT / f"apps/{id}/logo.png"
        if logo.is_file():
            shutil.copy2(logo, target / f"apps/{id}/logo.png")
            logo_hash = hashlib.sha256(logo.read_bytes()).hexdigest()[:12]
            modules[id]["logo"] = app["ui_prefix"] + f"logo.png?v={logo_hash}"
    manifest = json.dumps(modules).replace("<", "\\u003c").replace(">", "\\u003e")
    (target / "config.js").write_text("window.BMRA_MODULES = " + manifest + ";\n")
    index = target / "index.html"
    markup = index.read_text().replace('<script type="module" src="/hub.js"></script>', '<script src="/config.js"></script>\n  <script type="module" src="/src/hub.js"></script>')
    brand_logo = target / "shared/pctu-logo.png"
    brand_hash = hashlib.sha256(brand_logo.read_bytes()).hexdigest()[:12] if brand_logo.is_file() else ""
    if brand_hash:
        markup = markup.replace('/shared/pctu-logo.png"', f'/shared/pctu-logo.png?v={brand_hash}"')
    index.write_text(markup.replace("BMRA Workspace", html.escape(suite.get("site_title", "BMRA Workspace"))))
    (target / ".complete").write_text("ok\n")
    return modules


def render_unit(app, config_path):
    release = app["release_root"].removesuffix("/releases")
    projects = app["deploy_projects_dir"]
    data_root = str(Path(projects).parent)
    return f"""[Unit]
Description=BMRA Sanger API
After=network.target

[Service]
Type=simple
User=bmra-sanger
Group=bmra-sanger
WorkingDirectory={release}/current/backend
Environment=BMRA_SANGER_CONFIG={config_path}
Environment=SANGER_PROJECTS_DIR={projects}
ExecStart={release}/current/backend/.venv/bin/uvicorn bmra_sanger.main:app --host {app['host']} --port {app['port']}
Restart=on-failure
RestartSec=3
UMask=0027
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ProtectHome=true
ReadWritePaths={data_root} /var/lib/bmra/sanger

[Install]
WantedBy=multi-user.target"""


def render_nginx(suite, apps, frontend_current):
    tls = bool(suite.get("gateway_tls_certificate"))
    lines = [
        "server {",
        f"    listen {suite['gateway_host']}:{suite['gateway_port']}{' ssl' if tls else ''};",
        "    server_name _;",
        "    satisfy all;",
    ]
    for network in suite["gateway_allowed_cidrs"].split(","):
        if network.strip():
            lines.append(f"    allow {network.strip()};")
    lines.append("    deny all;")
    if tls:
        lines.extend([
            f"    ssl_certificate {suite['gateway_tls_certificate']};",
            f"    ssl_certificate_key {suite['gateway_tls_key']};",
        ])
    if suite.get("gateway_password_file"):
        lines.extend([
            '    auth_basic "BMRA Hub";',
            f"    auth_basic_user_file {suite['gateway_password_file']};",
        ])
    for id, app in apps.items():
        prefix = app["api_prefix"]
        lines.extend([
            f"    location ^~ {prefix}/ {{",
            *([f"        client_max_body_size {app['max_body_size']};"] if id in ("sanger", "student_portal", "primer_design") else []),
            f"        proxy_pass http://{app['host']}:{app['port']};",
            "        proxy_set_header Host $host;",
            "        proxy_set_header X-Forwarded-Proto $scheme;",
            "        proxy_set_header X-Forwarded-For $remote_addr;",
            "    }",
        ])
    lines.extend([
        "    location / {",
        f"        root {frontend_current};",
        "        index index.html;",
        "        try_files $uri $uri/ /index.html;",
        '        add_header Cache-Control "no-store" always;',
        "    }",
        "}",
    ])
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("field", "suite-field", "render-unit", "render-nginx", "build-frontend", "frontend-id", "validate"))
    parser.add_argument("argument", nargs="?")
    parser.add_argument("--config", type=Path, default=ROOT / "configs/framework.yaml")
    parser.add_argument("--app", default="sanger")
    args = parser.parse_args()
    suite, apps, root, current = suite_values(args.config)
    if args.command == "suite-field":
        print({"frontend_release_root": root, "frontend_current": current}.get(args.argument, suite.get(args.argument, "")))
    elif args.command == "field":
        print(apps[args.app][args.argument])
    elif args.command == "render-unit":
        config_path = absolute(args.argument or "/opt/bmra/apps/sanger/current/backend/config/sanger.yaml")
        print(render_unit(apps["sanger"], config_path))
    elif args.command == "render-nginx":
        print(render_nginx(suite, apps, current))
    elif args.command == "build-frontend":
        build(Path(args.argument))
    elif args.command == "frontend-id":
        digest = hashlib.sha256()
        directories = [ROOT / "apps/hub/frontend", ROOT / "packages/bmra_ui/frontend", *[ROOT / f"apps/{id}/frontend" for id in apps]]
        paths = [args.config, *[args.config.parent / "apps" / f"{id}.yaml" for id in apps], ROOT / "deploy/linux/configure.py", *[p for directory in directories for p in directory.rglob("*") if p.is_file()], *[ROOT / f"apps/{id}/logo.png" for id in apps if (ROOT / f"apps/{id}/logo.png").is_file()]]
        for path in sorted(paths):
            digest.update(str(path.relative_to(ROOT)).encode() + b"\0" + path.read_bytes())
        print(digest.hexdigest()[:16])
    else:
        print("Configuration valid")


if __name__ == "__main__":
    main()
