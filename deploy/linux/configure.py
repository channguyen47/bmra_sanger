#!/usr/bin/env python3
"""Validate suite/app deployment settings and assemble the static Hub release."""
import argparse
import html
import hashlib
import json
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def flat(path):
    values = {}
    for number, raw in enumerate(Path(path).read_text().splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith('#'):
            continue
        key, colon, value = line.partition(':')
        if not colon or not re.fullmatch(r'[a-z_]+', key) or key in values:
            raise ValueError(f'{path}:{number}: invalid field')
        values[key] = value.strip().strip('"\'')
    return values


def absolute(value):
    path = Path(value)
    if not path.is_absolute() or '..' in path.parts or not re.fullmatch(r'[/A-Za-z0-9_.-]+', value):
        raise ValueError(f'Invalid absolute path: {value}')
    return value


def app_values(path):
    raw = flat(path)
    allowed = {'projects_dir', 'deploy_projects_dir', 'host', 'port', 'allowed_cidrs', 'cors_origins', 'serve_frontend', 'app_id', 'name', 'description', 'api_prefix', 'ui_prefix', 'service_name', 'release_root'}
    if set(raw) - allowed:
        raise ValueError(f'Unknown app fields: {sorted(set(raw) - allowed)}')
    name = raw.get('app_id', 'sanger')
    if not re.fullmatch(r'[a-z][a-z0-9_-]*', name):
        raise ValueError('Invalid app_id')
    port = int(raw.get('port', '8102'))
    if not 1 <= port <= 65535:
        raise ValueError('Invalid port')
    host = raw.get('host', '127.0.0.1')
    import ipaddress
    ipaddress.ip_address(host)
    service = raw.get('service_name', f'bmra-{name}')
    if not re.fullmatch(r'bmra-[a-z0-9-]+', service):
        raise ValueError('Invalid service_name')
    api = raw.get('api_prefix', f'/api/{name}/v1')
    ui = raw.get('ui_prefix', f'/apps/{name}/')
    if api != f'/api/{name}/v1' or ui != f'/apps/{name}/':
        raise ValueError('App prefixes must follow /api/<id>/v1 and /apps/<id>/')
    release_root = absolute(raw.get('release_root', f'/opt/bmra/apps/{name}/releases'))
    if not release_root.startswith(f'/opt/bmra/apps/{name}/') or not release_root.endswith('/releases'):
        raise ValueError('release_root must be an app-owned /opt/bmra/apps/<id>/.../releases path')
    projects = raw.get('deploy_projects_dir', f'/srv/bmra/data/{name}/projects')
    absolute(projects)
    if not projects.startswith(f'/srv/bmra/data/{name}/'):
        raise ValueError('deploy_projects_dir must be under /srv/bmra/data/<id>/')
    return {**raw, 'app_id': name, 'name': raw.get('name', name.title()), 'description': raw.get('description', ''), 'port': str(port), 'host': host, 'service_name': service,
            'api_prefix': api, 'ui_prefix': ui, 'release_root': release_root,
            'deploy_projects_dir': projects}


def suite_values():
    raw = flat(ROOT / 'configs/framework.yaml')
    allowed = {'site_title', 'modules', 'frontend_release_root', 'frontend_current'}
    if set(raw) - allowed:
        raise ValueError(f'Unknown suite fields: {sorted(set(raw) - allowed)}')
    ids = [value.strip() for value in raw.get('modules', '').split(',') if value.strip()]
    if not ids or len(set(ids)) != len(ids):
        raise ValueError('Specify unique enabled modules')
    root = absolute(raw.get('frontend_release_root', '/opt/bmra/frontend/releases'))
    current = absolute(raw.get('frontend_current', '/opt/bmra/frontend/current'))
    if not root.startswith('/opt/bmra/frontend/') or not root.endswith('/releases') or current != root.removesuffix('/releases') + '/current':
        raise ValueError('Frontend release paths must share an /opt/bmra/frontend/... parent')
    apps = {}
    for id in ids:
        if not re.fullmatch(r'[a-z][a-z0-9_-]*', id):
            raise ValueError(f'Invalid module id: {id}')
        config = ROOT / f'apps/{id}/backend/config/framework.yaml'
        app = app_values(config)
        if app['app_id'] != id or not (ROOT / f'apps/{id}/frontend/module.html').is_file():
            raise ValueError(f'Incomplete frontend module: {id}')
        apps[id] = app
    ports = [item['port'] for item in apps.values()]
    if len(set(ports)) != len(ports):
        raise ValueError('Duplicate backend ports')
    return raw, apps, root, current


def build(target):
    suite, apps, _, _ = suite_values()
    target.mkdir(parents=True, exist_ok=False)
    shutil.copytree(ROOT / 'apps/hub/frontend', target, dirs_exist_ok=True)
    shutil.copytree(ROOT / 'packages/bmra_ui/frontend/assets', target / 'shared')
    modules = {}
    for id, app in apps.items():
        shutil.copytree(ROOT / f'apps/{id}/frontend', target / f'apps/{id}')
        modules[id] = {key: app[key] for key in ('name', 'description', 'ui_prefix', 'api_prefix')}
        logo = ROOT / f'apps/{id}/logo.png'
        if logo.is_file():
            shutil.copy2(logo, target / f'apps/{id}/logo.png')
            modules[id]['logo'] = app['ui_prefix'] + 'logo.png'
    # JSON is a valid JavaScript expression; escape HTML-sensitive characters in generated script.
    manifest = json.dumps(modules).replace('<', '\\u003c').replace('>', '\\u003e')
    (target / 'config.js').write_text('window.BMRA_MODULES = ' + manifest + ';\n')
    index = target / 'index.html'
    markup = index.read_text().replace('<script type="module" src="/hub.js"></script>', '<script src="/config.js"></script>\n  <script type="module" src="/src/hub.js"></script>')
    title = html.escape(suite.get('site_title', 'BMRA Workspace'))
    index.write_text(markup.replace('BMRA Workspace', title))
    # Static paths are absolute so the same frontend works at / and under /apps/<id>/.
    (target / '.complete').write_text('ok\n')
    return modules


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('command', choices=['field', 'suite-field', 'render-unit', 'build-frontend', 'frontend-id', 'validate'])
    parser.add_argument('argument', nargs='?')
    parser.add_argument('--config', default=str(ROOT / 'apps/sanger/backend/config/framework.yaml'))
    args = parser.parse_args()
    if args.command == 'suite-field':
        values, _, root, current = suite_values()
        print({'frontend_release_root': root, 'frontend_current': current}.get(args.argument, values.get(args.argument, '')))
    elif args.command == 'frontend-id':
        suite, apps, _, _ = suite_values()
        digest = hashlib.sha256()
        frontend_dirs = [ROOT / 'apps/hub/frontend', ROOT / 'packages/bmra_ui/frontend',
                         *[ROOT / f'apps/{id}/frontend' for id in apps]]
        paths = [ROOT / 'configs/framework.yaml',
                 *[p for directory in frontend_dirs for p in directory.rglob('*') if p.is_file()],
                 *[ROOT / f'apps/{id}/backend/config/framework.yaml' for id in apps],
                 *[ROOT / f'apps/{id}/logo.png' for id in apps if (ROOT / f'apps/{id}/logo.png').is_file()]]
        for path in sorted(paths):
            digest.update(str(path.relative_to(ROOT)).encode() + b'\0' + path.read_bytes())
        print(digest.hexdigest()[:16])
    elif args.command == 'build-frontend':
        build(Path(args.argument))
    else:
        app = app_values(args.config)
        if args.command == 'field':
            print(app[args.argument])
        elif args.command == 'validate':
            absolute(app['deploy_projects_dir'])
            print('Configuration valid')
        elif args.command == 'render-unit':
            release = app['release_root'].removesuffix('/releases')
            config = absolute(args.argument) if args.argument else str(Path(app['release_root']).parent / 'current/backend/config/framework.yaml')
            data_root = str(Path(app['deploy_projects_dir']).parent)
            frontend_env = ''
            if app.get('serve_frontend', 'false').lower() in {'1', 'true', 'yes'}:
                frontend_env = f"Environment=SANGER_FRONTEND_DIR={suite_values()[3]}\n"
            print(f'''[Unit]
Description=BMRA Sanger API
After=network.target

[Service]
Type=simple
User=bmra-sanger
Group=bmra-sanger
WorkingDirectory={release}/current/backend
Environment=BMRA_SANGER_CONFIG={config}
Environment=SANGER_PROJECTS_DIR={app['deploy_projects_dir']}
{frontend_env}ExecStart={release}/current/backend/.venv/bin/uvicorn bmra_sanger.main:app --host {app['host']} --port {app['port']}
Restart=on-failure
RestartSec=3
UMask=0027
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ProtectHome=true
ReadWritePaths={data_root} /var/lib/bmra/sanger

[Install]
WantedBy=multi-user.target''')


if __name__ == '__main__':
    main()
