# SPDX-License-Identifier: GPL-3.0-or-later

from unittest.mock import Mock

import pytest
from pyVmomi import vim

from ansible_collections.community.vmware.plugins.modules.vmware_all_snapshots_info import VMwareSnapshotInfo
from ...utils import AnsibleFailJson, fail_json


@pytest.fixture
def inventory():
    info = VMwareSnapshotInfo.__new__(VMwareSnapshotInfo)
    info.module = Mock()
    info.module.fail_json.side_effect = fail_json
    info.content = Mock()
    info.find_datacenter_by_name = Mock()
    return info


def test_datacenter_not_found(inventory):
    inventory.find_datacenter_by_name.return_value = None

    with pytest.raises(AnsibleFailJson) as failure:
        inventory.get_all_vms("missing-dc")

    assert failure.value.args[0]["msg"] == "Datacenter 'missing-dc' not found"
    inventory.content.viewManager.CreateContainerView.assert_not_called()


def test_datacenter_limits_vm_view(inventory):
    dc = vim.Datacenter("datacenter-1")
    inventory.find_datacenter_by_name.return_value = dc
    create_view = inventory.content.viewManager.CreateContainerView
    create_view.return_value.view = [vim.VirtualMachine("vm-1")]

    assert inventory.get_all_vms("my-dc") == create_view.return_value.view
    inventory.find_datacenter_by_name.assert_called_once_with("my-dc")
    create_view.assert_called_once_with(dc, [vim.VirtualMachine], True)
    create_view.return_value.Destroy.assert_called_once_with()
