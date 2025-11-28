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

    def __init__(self, service='PVE', timeout=5, sudo=False):
        """Initialize the command base session.
        
        Args:
            service: Service type (default: 'PVE')
            timeout: Command timeout in seconds (default: 5)
            sudo: Whether to use sudo for commands (default: False)
        """
        self.service = service
        self.timeout = timeout
        self.sudo = sudo
        self.service_url = SERVICES.get(service, '')
        self.platform = platform.system().lower()

    def _exec(self, cmd):
        """Execute a command. To be implemented by subclasses.
        
        Args:
            cmd: Command to execute
            
        Returns:
            Command output and status code
        """
        raise NotImplementedError("This method should be implemented by subclasses")

    def request(self, method, url, data=None, params=None, headers=None):
        """Make a request by constructing and executing a command.
        
        Args:
            method: HTTP method (GET, POST, PUT, DELETE)
            url: Request URL
            data: Request body data
            params: Query parameters
            headers: Request headers (ignored in command implementation)
            
        Returns:
            Response object containing status code and content
        """
        cmd = []
        if self.sudo:
            cmd.extend(['sudo'])

        # Add the base service command
        cmd.extend(shell_split(self.service_url))

        # Add method
        cmd.extend(['--method', method.upper()])

        # Add URL
        cmd.extend(['--path', url])

        # Add parameters
        if params:
            for key, value in params.items():
                if isinstance(value, (list, tuple)):
                    for v in value:
                        cmd.extend(['--arg', f"{key}={v}"])
                else:
                    cmd.extend(['--arg', f"{key}={value}"])

        # Add data
        if data:
            if isinstance(data, dict):
                data = json.dumps(data)
            cmd.extend(['--data', data])

        # Execute command
        output, status_code = self._exec(cmd)

        return Response(output, status_code)

    def upload_file_obj(self, file_obj, remote_path):
        """Upload a file object to a remote path.
        
        Args:
            file_obj: File-like object to upload
            remote_path: Destination path on the server
            
        Returns:
            Response object containing status code and content
        """
        raise NotImplementedError("File upload not implemented in base class")


class JsonSimpleSerializer:
    def loads(self, response):
        try:
            return json.loads(response.content)
        except (UnicodeDecodeError, ValueError):
            return {"errors": response.content}

    def loads_errors(self, response):
        """TODO: Implement this function"""
        try:
            content = json.loads(response.content)
            if isinstance(content, dict):
                return content.get("errors", response.content)
            return response.content
        except (UnicodeDecodeError, ValueError):
            return response.content


class CommandBaseBackend:
    def __init__(self):
        self.session = None
        self.target = None

    def get_session(self):
        return self.session

    def get_base_url(self):
        """TODO: Implement this function"""
        return ""

    def get_serializer(self):
        return JsonSimpleSerializer()
