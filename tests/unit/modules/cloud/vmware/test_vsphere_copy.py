# -*- coding: utf-8 -*-
# Copyright: (c) 2026, Ansible Project
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function
__metaclass__ = type

import errno
import os
import tempfile
import unittest
from unittest import mock
from urllib.error import URLError

from ansible_collections.community.vmware.plugins.modules import vsphere_copy


class AnsibleFailJson(Exception):
    """Exception raised by the mocked module.fail_json."""

    def __init__(self, kwargs):
        kwargs["failed"] = True
        self.kwargs = kwargs
        super(AnsibleFailJson, self).__init__(kwargs.get("msg"))


class TestVsphereCopyUploadErrors(unittest.TestCase):

    def setUp(self):
        fd, self.src = tempfile.mkstemp()
        os.write(fd, b"vmdk-data")
        os.close(fd)
        self.addCleanup(os.unlink, self.src)

    def _run_main(self, open_url_side_effect):
        module = mock.Mock()
        module.params = {
            "hostname": "vcenter.example.com",
            "username": "user",
            "password": "secret",
            "src": self.src,
            "datacenter": "DC1",
            "datastore": "datastore1",
            "path": "images/test.vmdk",
            "diskformat": None,
            "validate_certs": True,
            "timeout": 10,
        }
        module.check_mode = False

        def fail_json(**kwargs):
            raise AnsibleFailJson(kwargs)

        module.fail_json.side_effect = fail_json

        with mock.patch.object(vsphere_copy, "AnsibleModule", return_value=module), \
                mock.patch.object(vsphere_copy, "open_url", side_effect=open_url_side_effect):
            with self.assertRaises(AnsibleFailJson) as ctx:
                vsphere_copy.main()
        return ctx.exception.kwargs

    def test_urlerror_is_reported_by_fail_json(self):
        reason = "Name or service not known"
        result = self._run_main(URLError(reason))
        self.assertIn(reason, result["msg"])
        self.assertEqual(result["url"], "https://vcenter.example.com/folder/images/test.vmdk?dsName=datastore1&dcPath=DC1")

    def test_connection_reset_is_reported_as_file_in_use(self):
        result = self._run_main(ConnectionResetError(errno.ECONNRESET, "Connection reset by peer"))
        self.assertIn("image probably in use", result["msg"])
        self.assertEqual(result["errno"], errno.ECONNRESET)

    def test_socket_error_is_reported_by_fail_json(self):
        result = self._run_main(TimeoutError("timed out"))
        self.assertIn("timed out", result["msg"])
        self.assertIsNone(result["errno"])


if __name__ == "__main__":
    unittest.main()
