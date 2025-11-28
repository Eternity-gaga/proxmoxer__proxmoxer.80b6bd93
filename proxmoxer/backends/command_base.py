__author__ = "Oleg Butovich"
__copyright__ = "(c) Oleg Butovich 2013-2017"
__license__ = "MIT"


import json
import logging
import platform
import re
from itertools import chain
from shlex import split as shell_split

from proxmoxer.core import SERVICES

logger = logging.getLogger(__name__)
logger.setLevel(level=logging.WARNING)


try:
    from shlex import join

    def shell_join(args):
        return join(args)

except ImportError:
    from shlex import quote

    def shell_join(args):
        return " ".join([quote(arg) for arg in args])


class Response:
    def __init__(self, content, status_code):
        self.status_code = status_code
        self.content = content
        self.text = str(content)
        self.headers = {"content-type": "application/json"}

    def __str__(self):
        return f"Response ({self.status_code}) {self.content}"


class CommandBaseSession:
    def __init__(
        self,
        service="PVE",
        timeout=5,
        sudo=False,
    ):
        self.service = service.lower()
        self.timeout = timeout
        self.sudo = sudo

    def _exec(self, cmd):
        raise NotImplementedError()

    # noinspection PyUnusedLocal
    def request(self, method, url, data=None, params=None, headers=None):
        """TODO: Implement this function"""
        cmd = ["curl", "-s", "-S", "-k", "--connect-timeout", str(self.timeout)]
    
        if self.sudo:
            cmd = ["sudo"] + cmd
    
        # Add method
        cmd.extend(["-X", method.upper()])
    
        # Add headers
        if headers:
            for key, value in headers.items():
                cmd.extend(["-H", f"{key}: {value}"])
    
        # Add content-type if not specified and we have data
        if data and not any(h.lower().startswith("content-type:") for h in cmd if h.startswith("-H")):
            cmd.extend(["-H", "Content-Type: application/json"])
    
        # Add query parameters
        if params:
            url += "?" + "&".join(f"{k}={v}" for k, v in params.items())
    
        # Add data
        if data:
            if isinstance(data, dict):
                data = json.dumps(data)
            cmd.extend(["--data", data])
    
        # Add URL
        cmd.append(url)
    
        # Execute command
        output, status_code = self._exec(cmd)
    
        return Response(output, status_code)

    def upload_file_obj(self, file_obj, remote_path):
        raise NotImplementedError()


class JsonSimpleSerializer:
    def loads(self, response):
        try:
            return json.loads(response.content)
        except (UnicodeDecodeError, ValueError):
            return {"errors": response.content}

    def loads_errors(self, response):
        try:
            return json.loads(response.text).get("errors")
        except (UnicodeDecodeError, ValueError):
            return {"errors": response.content}


class CommandBaseBackend:
    def __init__(self):
        self.session = None
        self.target = None

    def get_session(self):
        return self.session

    def get_base_url(self):
        return ""

    def get_serializer(self):
        return JsonSimpleSerializer()
