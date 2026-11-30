# GNU General Public License v3.0+ (see LICENSES/GPL-3.0-or-later.txt or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later

from unittest.mock import Mock

import pytest
from pyVmomi import vim

from ansible_collections.community.vmware.plugins.modules import vmware_dvswitch_pvlans


@pytest.mark.parametrize("secondary_ids, expected_additions", [
    ([101, 102], [102]),
    ([102, 101], [102]),
    ([101], []),
])
def test_reconcile_secondary_pvlans(monkeypatch, secondary_ids, expected_additions):
    switch = Mock()
    switch.config.configVersion = "1"
    entry = vim.dvs.VmwareDistributedVirtualSwitch.PvlanMapEntry
    switch.config.pvlanConfig = [
        entry(primaryVlanId=100, secondaryVlanId=100, pvlanType="promiscuous"),
        entry(primaryVlanId=100, secondaryVlanId=101, pvlanType="community"),
    ]

    manager = object.__new__(vmware_dvswitch_pvlans.VMwareDvSwitchPvlans)
    manager.module = Mock(check_mode=False)
    manager.switch_name = "dvSwitch"
    manager.dvs = switch
    manager.primary_pvlans = [{"primary_pvlan_id": 100}]
    manager.secondary_pvlans = [
        {"primary_pvlan_id": 100, "secondary_pvlan_id": vlan_id, "pvlan_type": "community"}
        for vlan_id in secondary_ids
    ]
    monkeypatch.setattr(vmware_dvswitch_pvlans, "wait_for_task", Mock())

    manager.ensure()

    assert manager.module.exit_json.call_args.kwargs["changed"] == bool(expected_additions)
    if expected_additions:
        switch.ReconfigureDvs_Task.assert_called_once()
        spec = switch.ReconfigureDvs_Task.call_args.args[0]
        assert [(change.operation, change.pvlanEntry.primaryVlanId,
                 change.pvlanEntry.secondaryVlanId, change.pvlanEntry.pvlanType)
                for change in spec.pvlanConfigSpec] == [
                    ("add", 100, vlan_id, "community") for vlan_id in expected_additions
                ]
    else:
        switch.ReconfigureDvs_Task.assert_not_called()
