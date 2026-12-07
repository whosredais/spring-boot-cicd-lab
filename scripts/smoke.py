"""Test HTTP réel du conteneur, avec attente bornée et nettoyage ciblé."""
import json
from pathlib import Path
import subprocess
import sys
import time
import urllib.request

image = sys.argv[1]
name = 'cicd-smoke'
container = None
try:
    container = subprocess.check_output([
        'docker', 'run', '-d', '--name', name, '-p', '127.0.0.1::8080', image
    ], text=True).strip()
    port = subprocess.check_output(['docker', 'port', container, '8080/tcp'], text=True).strip().rsplit(':', 1)[1]
    url = 'http://127.0.0.1:' + port + '/hello'
    deadline = time.monotonic() + 120
    while True:
        try:
            with urllib.request.urlopen(url, timeout=3) as response:
                status, body = response.status, response.read().decode('utf-8')
            break
        except OSError:
            if time.monotonic() > deadline:
                raise RuntimeError('Le conteneur ne répond pas après 120 secondes.')
            time.sleep(2)
    assert status == 200 and body == 'Hello from Spring Boot!', (status, body)
    result = {'image': image, 'httpStatus': status, 'body': body}
    Path('reports').mkdir(exist_ok=True)
    Path('reports/container-smoke.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    print(json.dumps(result), flush=True)
finally:
    if container:
        subprocess.run(['docker', 'logs', container], check=False)
        subprocess.run(['docker', 'rm', '-f', container], check=False)
