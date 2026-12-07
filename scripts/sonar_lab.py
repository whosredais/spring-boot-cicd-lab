"""Instance SonarQube jetable du lab ; aucun identifiant dans les artefacts."""
from pathlib import Path
import argparse
import base64
from datetime import date, timedelta
import json
import os
import secrets
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

PROJECT = 'spring-boot-cicd-lab'

def api(host, endpoint, params=None, credentials=None, post=False):
    encoded = urllib.parse.urlencode(params or {}).encode('utf-8')
    url = host.rstrip('/') + '/api/' + endpoint
    if not post and encoded:
        url += '?' + encoded.decode('utf-8')
    headers = {}
    if credentials:
        user, password = credentials
        headers['Authorization'] = 'Basic ' + base64.b64encode((user + ':' + password).encode('utf-8')).decode('ascii')
    request = urllib.request.Request(url, data=encoded if post else None, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            raw = response.read()
        return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as error:
        # Les paramètres d'authentification ne sont jamais imprimés.
        message = error.read().decode('utf-8', errors='replace')
        raise RuntimeError(endpoint + ': HTTP ' + str(error.code) + ' ' + message) from None


def wait_ready(host, seconds):
    deadline = time.monotonic() + seconds
    last = 'indisponible'
    while time.monotonic() < deadline:
        try:
            status = api(host, 'system/status')
            last = status.get('status', 'inconnu')
            if last == 'UP':
                print('SonarQube UP — version ' + status.get('version', '?'), flush=True)
                return status
        except (OSError, RuntimeError):
            pass
        time.sleep(5)
    raise RuntimeError('SonarQube non disponible après attente ; dernier état : ' + last)


def configure_gate(host, credentials):
    name = 'CI-CD - Couverture 80'
    existing = api(host, 'qualitygates/list', credentials=credentials)
    gate = next((g for g in existing.get('qualitygates', []) if g['name'] == name), None)
    if gate is None:
        gate = api(host, 'qualitygates/create', {'name': name}, credentials, post=True)
    details = api(host, 'qualitygates/show', {'name': name}, credentials)
    if not any(condition.get('metric') == 'coverage' for condition in details.get('conditions', [])):
        api(host, 'qualitygates/create_condition', {'gateName': name, 'metric': 'coverage', 'op': 'LT', 'error': '80'}, credentials, post=True)
    api(host, 'qualitygates/select', {'gateName': name, 'projectKey': PROJECT}, credentials, post=True)
    print('Quality Gate pédagogique assigné : couverture globale >= 80 %.', flush=True)


def configure_profile(host, credentials):
    name = 'CI-CD Java'
    profiles = api(host, 'qualityprofiles/search', {'language': 'java'}, credentials)['profiles']
    profile = next((p for p in profiles if p['name'] == name), None)
    if profile is None:
        profile = api(host, 'qualityprofiles/create', {'language': 'java', 'name': name}, credentials, post=True)['profile']
        parent = next(p['name'] for p in profiles if p['isDefault'])
        api(host, 'qualityprofiles/change_parent', {'language': 'java', 'qualityProfile': name, 'parentQualityProfile': parent}, credentials, post=True)
    for rule in ['java:S1481']:
        api(host, 'qualityprofiles/activate_rule', {'key': profile['key'], 'rule': rule}, credentials, post=True)
    api(host, 'qualityprofiles/add_project', {'language': 'java', 'qualityProfile': name, 'project': PROJECT}, credentials, post=True)
    print('Profil Java dérivé du profil par défaut avec la règle des variables inutilisées.', flush=True)



def bootstrap(args):
    wait_ready(args.host, args.timeout)
    password = 'Aa1!' + secrets.token_urlsafe(32)
    api(args.host, 'users/change_password', {
        'login': 'admin', 'previousPassword': 'admin', 'password': password
    }, ('admin', 'admin'), post=True)
    credentials = ('admin', password)
    api(args.host, 'projects/create', {'project': PROJECT, 'name': 'Spring Boot CI-CD Lab'}, credentials, post=True)
    configure_profile(args.host, credentials)
    configure_gate(args.host, credentials)
    token = api(args.host, 'user_tokens/generate', {
        'name': 'ci-project-token', 'type': 'PROJECT_ANALYSIS_TOKEN',
        'projectKey': PROJECT, 'expirationDate': str(date.today() + timedelta(days=1))
    }, credentials, post=True)['token']
    # Le fichier reste dans RUNNER_TEMP, jamais dans le dépôt ni dans un upload.
    state = Path(args.state)
    state.write_text(json.dumps({'admin_password': password, 'token': token}), encoding='utf-8')
    state.chmod(0o600)
    if args.github:
        print('::add-mask::' + password)
        print('::add-mask::' + token)
        with open(os.environ['GITHUB_ENV'], 'a', encoding='utf-8') as env:
            env.write('SONAR_TOKEN=' + token + '\n')
            env.write('SONAR_HOST_URL=' + args.host + '\n')
    print('Projet et token temporaires prêts ; couverture globale exigée : 80 %.')

def collect(args):
    credentials = None
    if args.state and Path(args.state).exists():
        state = json.loads(Path(args.state).read_text())
        credentials = ('admin', state['admin_password'])
    elif os.environ.get('SONAR_TOKEN'):
        credentials = (os.environ['SONAR_TOKEN'], '')
    report = Path(args.report)
    if report.exists():
        properties = dict(line.split('=', 1) for line in report.read_text(encoding='utf-8').splitlines() if '=' in line)
        task_id = properties.get('ceTaskId')
        if task_id:
            for _ in range(90):
                task = api(args.host, 'ce/task', {'id': task_id}, credentials)['task']
                if task['status'] in {'SUCCESS', 'FAILED', 'CANCELED'}:
                    break
                time.sleep(2)
            if task['status'] != 'SUCCESS':
                raise RuntimeError('Traitement SonarQube : ' + task['status'])
    measures = api(args.host, 'measures/component', {
        'component': PROJECT,
        'metricKeys': 'bugs,vulnerabilities,code_smells,security_hotspots,coverage,line_coverage,duplicated_lines_density,sqale_index,ncloc,alert_status'
    }, credentials)
    issues = api(args.host, 'issues/search', {'componentKeys': PROJECT, 'ps': '100', 'resolved': 'false'}, credentials)
    hotspots = api(args.host, 'hotspots/search', {'project': PROJECT, 'ps': '100'}, credentials)
    quality_gate = api(args.host, 'qualitygates/project_status', {'projectKey': PROJECT}, credentials)
    applied_gate = api(args.host, 'qualitygates/get_by_project', {'project': PROJECT}, credentials)
    result = {'server': api(args.host, 'system/status'), 'measures': measures, 'issues': issues,
              'hotspots': hotspots, 'qualityGate': quality_gate, 'appliedGate': applied_gate}
    target = Path(args.output)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'metrics': {m['metric']: m.get('value') for m in measures['component']['measures']},
                      'gate': quality_gate['projectStatus']['status']}, ensure_ascii=True), flush=True)



if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser()
    parser.add_argument('command', choices=['bootstrap', 'collect'])
    parser.add_argument('--host', default=os.environ.get('SONAR_HOST_URL', 'http://localhost:9000'))
    parser.add_argument('--state', required=True)
    parser.add_argument('--timeout', type=int, default=300)
    parser.add_argument('--github', action='store_true')
    parser.add_argument('--report', default='target/sonar/report-task.txt')
    parser.add_argument('--output', default='reports/sonarqube.json')
    args = parser.parse_args()
    bootstrap(args) if args.command == 'bootstrap' else collect(args)
