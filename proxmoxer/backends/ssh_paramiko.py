__author__ = "Oleg Butovich"
__copyright__ = "(c) Oleg Butovich 2013-2017"
__license__ = "MIT"

# spell-checker:ignore putfo

import logging
import os

from proxmoxer.backends.command_base import (
    CommandBaseBackend,
    CommandBaseSession,
    shell_join,
)

logger = logging.getLogger(__name__)
logger.setLevel(level=logging.WARNING)

try:
    import paramiko
except ImportError:
    import sys

    logger.error("Chosen backend requires 'paramiko' module\n")
    sys.exit(1)


class SshParamikoSession(CommandBaseSession):

    def __init__(self, host, user, password=None, private_key_file=None,
        port=22, **kwargs):
        """Initialize SSH session with paramiko"""
        self.host = host
        self.user = user
        self.password = password
        self.private_key_file = private_key_file
        self.port = port
        self.ssh_client = paramiko.SSHClient()
        self.ssh_client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        self.sftp = None
        self._connect()

    def _connect(self):
        """Establish SSH connection"""
        try:
            if self.private_key_file:
                private_key = paramiko.RSAKey.from_private_key_file(self.private_key_file)
                self.ssh_client.connect(
                    hostname=self.host,
                    username=self.user,
                    pkey=private_key,
                    port=self.port
                )
            else:
                self.ssh_client.connect(
                    hostname=self.host,
                    username=self.user,
                    password=self.password,
                    port=self.port
                )
            self.sftp = self.ssh_client.open_sftp()
        except Exception as e:
            logger.error("SSH connection failed: %s", str(e))
            raise

    def _exec(self, cmd):
        """Execute command over SSH"""
        try:
            stdin, stdout, stderr = self.ssh_client.exec_command(cmd)
            return stdout.read().decode('utf-8')
        except Exception as e:
            logger.error("Command execution failed: %s", str(e))
            raise

    def upload_file_obj(self, file_obj, remote_path):
        """Upload file object to remote path via SFTP"""
        try:
            self.sftp.putfo(file_obj, remote_path)
        except Exception as e:
            logger.error("File upload failed: %s", str(e))
            raise


class Backend(CommandBaseBackend):
    def __init__(self, *args, **kwargs):
        self.session = SshParamikoSession(*args, **kwargs)
        self.target = self.session.host
