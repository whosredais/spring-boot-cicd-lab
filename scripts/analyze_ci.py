"""Relance seulement une résolution Maven limitée par HTTP 429, jamais un gate rouge."""
import os
import subprocess
import sys
import time

command = [
    __import__('shutil').which('mvn.cmd' if os.name == 'nt' else 'mvn'), '-B', '-ntp',
    'org.sonarsource.scanner.maven:sonar-maven-plugin:5.9.0.7382:sonar',
    '-Dsonar.scanner.skipJreProvisioning=true',
    '-Dsonar.qualitygate.wait=true', '-Dsonar.qualitygate.timeout=300',
]
for attempt in range(1, 4):
    process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                               text=True, encoding='utf-8', errors='replace')
    lines = []
    for line in process.stdout:
        print(line, end='', flush=True)
        lines.append(line)
    code = process.wait()
    output = ''.join(lines)
    if code == 0:
        sys.exit(0)
    retry = ('429' in output and 'Could not transfer artifact' in output
             and 'QUALITY GATE STATUS: FAILED' not in output)
    if not retry or attempt == 3:
        sys.exit(code)
    print('Limite Maven Central 429 : nouvelle tentative de téléchargement.', flush=True)
    time.sleep(15 * attempt)
