import os

import pytest

import testinfra.utils.ansible_runner

testinfra_hosts = testinfra.utils.ansible_runner.AnsibleRunner(
    os.environ['MOLECULE_INVENTORY_FILE']).get_hosts('all')


def test_hosts_file(host):
    f = host.file('/etc/hosts')

    assert f.exists
    assert f.user == 'root'
    assert f.group == 'root'


# The docker role installs docker.com engine packages on Debian family
# hosts only. The ansible verifier (molecule/*/verify.yml) is the
# authoritative check — it also proves the daemon runs containers.
DEBIAN_FAMILY = ('debian', 'ubuntu')


def _debian_only(host):
    if host.system_info.distribution not in DEBIAN_FAMILY:
        pytest.skip('docker role installs on Debian family only')


def test_docker_package_installed(host):
    _debian_only(host)

    assert host.package('docker-ce').is_installed


def test_docker_service(host):
    _debian_only(host)
    svc = host.service('docker')

    assert svc.is_enabled
    assert svc.is_running


def test_docker_binary(host):
    _debian_only(host)

    assert host.file('/usr/bin/docker').exists


def test_docker_group(host):
    _debian_only(host)

    assert host.group('docker').exists


# NOTE: testinfra tests run via `pytest` against the molecule inventory.
# They require the paramiko package (in pyproject.toml) and resolvable
# SSH targets — prefer the ansible verifier (verify.yml) which runs
# inside the molecule inventory context.
