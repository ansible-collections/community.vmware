# SPDX-License-Identifier: GPL-3.0-or-later

from unittest.mock import Mock, patch

import pytest
from pyVmomi import vim

from ansible_collections.community.vmware.plugins.modules import vmware_guest_cross_vc_clone as cross_vc
from ...utils import AnsibleFailJson, fail_json


@pytest.fixture
def manager():
    manager = cross_vc.CrossVCCloneManager.__new__(cross_vc.CrossVCCloneManager)
    manager.destination_content = Mock()
    manager.module = Mock()
    manager.module.fail_json.side_effect = fail_json
    manager.params = {'destination_vm_name': 'copy'}
    manager.vm_obj = Mock()
    manager.clone_spec = vim.vm.CloneSpec()
    manager.timeout = 60
    manager.get_new_vm_info = Mock()
    return manager


@pytest.mark.parametrize('folder_name', ['/DE/DC/vm/Templates', 'DE/DC/vm/Templates', 'Templates'])
def test_clone_uses_destination_folder(manager, folder_name):
    target = vim.Folder('group-42')
    manager.params['destination_vm_folder'] = folder_name
    lookup = manager.destination_content.searchIndex.FindByInventoryPath
    lookup.return_value = target
    with patch.object(cross_vc, 'find_folder_by_name', return_value=target) as by_name, patch.object(cross_vc, 'wait_for_task'):
        manager.clone()

    if '/' in folder_name:
        lookup.assert_called_once_with(folder_name)
        by_name.assert_not_called()
    else:
        lookup.assert_not_called()
        by_name.assert_called_once_with(content=manager.destination_content, folder_name=folder_name)
    manager.vm_obj.Clone.assert_called_once_with(folder=target, name='copy', spec=manager.clone_spec)


@pytest.mark.parametrize('target', [None, vim.VirtualMachine('vm-42')])
def test_invalid_destination_path_stops_clone(manager, target):
    manager.params['destination_vm_folder'] = '/DE/DC/vm/missing-or-vm'
    manager.destination_content.searchIndex.FindByInventoryPath.return_value = target
    with patch.object(cross_vc, 'find_folder_by_name', return_value=None) as by_name, pytest.raises(AnsibleFailJson):
        manager.clone()
    by_name.assert_not_called()
    manager.vm_obj.Clone.assert_not_called()
