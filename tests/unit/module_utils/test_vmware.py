# -*- coding: utf-8 -*-
# Copyright: (c) 2018, Ansible Project
# Copyright: (c) 2018, Abhijeet Kasurde <akasurde@redhat.com>
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function
__metaclass__ = type

from types import SimpleNamespace

import pytest

from unittest import mock

pyvmomi = pytest.importorskip('pyVmomi')

from ansible_collections.community.vmware.plugins.module_utils.vmware import option_diff

import ansible_collections.community.vmware.plugins.module_utils.vmware as vmware_module_utils


test_data = [
    (
        dict(
            username='Administrator@vsphere.local',
            password='Esxi@123$%',
            hostname=False,
            port=443,
            validate_certs=False,
            proxy_host=None,
            proxy_port=None,
        ),
        "Hostname parameter is missing. Please specify this parameter in task or"
        " export environment variable like 'export VMWARE_HOST=ESXI_HOSTNAME'"
    ),
    (
        dict(
            username=False,
            password='Esxi@123$%',
            hostname='esxi1',
            port=443,
            validate_certs=False,
        ),
        "Username parameter is missing. Please specify this parameter in task or"
        " export environment variable like 'export VMWARE_USER=ESXI_USERNAME'"
    ),
    (
        dict(
            username='Administrator@vsphere.local',
            password=False,
            hostname='esxi1',
            port=443,
            validate_certs=False,
        ),
        "Password parameter is missing. Please specify this parameter in task or"
        " export environment variable like 'export VMWARE_PASSWORD=ESXI_PASSWORD'"
    ),
    (
        dict(
            username='Administrator@vsphere.local',
            password='Esxi@123$%',
            hostname='esxi1',
            port=443,
            proxy_host=None,
            proxy_port=None,
            validate_certs=True,
        ),
        "certificate verify failed"
    ),
    (
        dict(
            username='Administrator@vsphere.local',
            password='Esxi@123$%',
            hostname='esxi1',
            port=443,
            proxy_host='myproxyserver.com',
            proxy_port=80,
            validate_certs=False,
        ),
        " [proxy: myproxyserver.com:80]"
    ),
]

test_ids = [
    'hostname',
    'username',
    'password',
    'validate_certs',
    'valid_http_proxy',
]


class FailJsonException(BaseException):
    pass


@pytest.fixture
def fake_ansible_module():
    ret = mock.Mock()
    ret.params = test_data[3][0]
    ret.tmpdir = None
    ret.fail_json.side_effect = FailJsonException()
    return ret


testdata = [
    ('HAS_PYVMOMI', 'PyVmomi'),
]


@pytest.mark.parametrize("key,libname", testdata)
def test_lib_loading_failure(monkeypatch, fake_ansible_module, key, libname):
    """ Test if Pyvmomi is present or not"""
    monkeypatch.setattr(vmware_module_utils, key, False)
    with pytest.raises(FailJsonException):
        vmware_module_utils.PyVmomi(fake_ansible_module)
    error_str = 'Failed to import the required Python library (%s)' % libname
    fake_ansible_module.fail_json.assert_called_once()
    assert error_str in fake_ansible_module.fail_json.call_args[1]['msg']


@pytest.mark.parametrize("test_options, test_current_options, test_truthy_strings_as_bool", [
    ({"data": True}, [], True),
    ({"data": 1}, [], True),
    ({"data": 1.2}, [], True),
    ({"data": 'string'}, [], True),
    ({"data": True}, [], False),
    ({"data": 1}, [], False),
    ({"data": 1.2}, [], False),
    ({"data": 'string'}, [], False),
])
def test_option_diff(test_options, test_current_options, test_truthy_strings_as_bool):
    assert option_diff(test_options, test_current_options, test_truthy_strings_as_bool)[0].value == test_options["data"]


def _make_summary(das_vm_protection=None, host=None):
    return SimpleNamespace(
        runtime=SimpleNamespace(
            powerState='poweredOn',
            question=None,
            consolidationNeeded=False,
            host=host,
            dasVmProtection=das_vm_protection,
        ),
        guest=SimpleNamespace(
            guestFullName='Ubuntu Linux (64-bit)',
            guestId='ubuntu64Guest',
        ),
        customValue=[],
        config=SimpleNamespace(tpmPresent=False),
    )


def _make_fake_vm(summary_getter):
    class FakeVM(object):
        _moId = 'vm-42'
        datastore = []
        layout = None
        snapshot = None

        def __init__(self):
            self.config = SimpleNamespace(
                name='test-vm',
                uuid='1234-5678',
                hardware=SimpleNamespace(
                    numCPU=2,
                    numCoresPerSocket=1,
                    memoryMB=2048,
                    device=[],
                ),
                template=False,
                version='vmx-19',
                instanceUuid='abcd-ef01',
                annotation='',
                files=None,
                extraConfig=[],
                keyId=None,
            )
            self.guest = SimpleNamespace(
                toolsRunningStatus='guestToolsRunning',
                toolsVersion='12345',
                net=[],
                ipAddress=None,
            )

        @property
        def summary(self):
            return summary_getter()

    return FakeVM()


@pytest.mark.parametrize('das_vm_protection, expected_ha_state', [
    (None, None),
    (SimpleNamespace(dasProtected=True), True),
    (SimpleNamespace(dasProtected=False), False),
])
def test_gather_vm_facts_das_vm_protection_values(monkeypatch, das_vm_protection, expected_ha_state):
    monkeypatch.setattr(vmware_module_utils.PyVmomi, 'get_vm_path', staticmethod(lambda content, vm: '/dc/vm'))
    summary = _make_summary(das_vm_protection=das_vm_protection)
    vm = _make_fake_vm(lambda: summary)
    content = SimpleNamespace(customFieldsManager=None)

    facts = vmware_module_utils.gather_vm_facts(content, vm)

    assert facts['hw_guest_ha_state'] is expected_ha_state
    assert facts['hw_name'] == 'test-vm'


def test_gather_vm_facts_das_vm_protection_race_on_summary(monkeypatch):
    """Simulate pyVmomi returning a non-None dasVmProtection first, then None on a later vm.summary read."""
    monkeypatch.setattr(vmware_module_utils.PyVmomi, 'get_vm_path', staticmethod(lambda content, vm: '/dc/vm'))
    protected_summary = _make_summary(das_vm_protection=SimpleNamespace(dasProtected=True))
    unprotected_summary = _make_summary(das_vm_protection=None)
    calls = {'count': 0}

    def rotating_summary():
        calls['count'] += 1
        if calls['count'] <= 7:
            return protected_summary
        return unprotected_summary

    vm = _make_fake_vm(rotating_summary)
    content = SimpleNamespace(customFieldsManager=None)

    facts = vmware_module_utils.gather_vm_facts(content, vm)

    assert facts['hw_guest_ha_state'] is True
    assert calls['count'] == 1


def test_gather_vm_facts_das_vm_protection_race_on_attribute(monkeypatch):
    """Verify runtime.dasVmProtection is read once even if its attribute changes between accesses."""
    monkeypatch.setattr(vmware_module_utils.PyVmomi, 'get_vm_path', staticmethod(lambda content, vm: '/dc/vm'))
    das_reads = {'count': 0}

    class RacingRuntime(object):
        powerState = 'poweredOn'
        question = None
        consolidationNeeded = False
        host = None

        @property
        def dasVmProtection(self):
            das_reads['count'] += 1
            if das_reads['count'] == 1:
                return SimpleNamespace(dasProtected=True)
            return None

    summary = _make_summary()
    summary.runtime = RacingRuntime()
    vm = _make_fake_vm(lambda: summary)
    content = SimpleNamespace(customFieldsManager=None)

    facts = vmware_module_utils.gather_vm_facts(content, vm)

    assert facts['hw_guest_ha_state'] is True
    assert das_reads['count'] == 1


def test_gather_vm_facts_host_read_once(monkeypatch):
    """Verify runtime.host is read once even if its attribute becomes None on a subsequent read."""
    monkeypatch.setattr(vmware_module_utils.PyVmomi, 'get_vm_path', staticmethod(lambda content, vm: '/dc/vm'))
    host_reads = {'count': 0}
    fake_host = SimpleNamespace(
        summary=SimpleNamespace(config=SimpleNamespace(name='esxi-01.local')),
        parent=None,
    )

    class RacingHostRuntime(object):
        powerState = 'poweredOn'
        question = None
        consolidationNeeded = False
        dasVmProtection = None

        @property
        def host(self):
            host_reads['count'] += 1
            if host_reads['count'] == 1:
                return fake_host
            return None

    summary = _make_summary()
    summary.runtime = RacingHostRuntime()
    vm = _make_fake_vm(lambda: summary)
    content = SimpleNamespace(customFieldsManager=None)

    facts = vmware_module_utils.gather_vm_facts(content, vm)

    assert facts['hw_esxi_host'] == 'esxi-01.local'
    assert facts['hw_cluster'] is None
    assert host_reads['count'] == 1
