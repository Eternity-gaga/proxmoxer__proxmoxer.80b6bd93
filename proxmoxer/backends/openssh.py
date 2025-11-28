__author__ = "Oleg Butovich"
__copyright__ = "(c) Oleg Butovich 2013-2017"
__license__ = "MIT"

import logging

from proxmoxer.backends.command_base import (
    CommandBaseBackend,
    CommandBaseSession,
    shell_join,
)

logger = logging.getLogger(__name__)
logger.setLevel(level=logging.WARNING)

try:
    import openssh_wrapper
except ImportError:
    import sys

    logger.error("Chosen backend requires 'openssh_wrapper' module\n")
    sys.exit(1)


class OpenSSHSession(CommandBaseSession):

    def __init__(self, host, user, config_file=None, port=22, identity_file
        =None, forward_ssh_agent=False, **kwargs):
        """Initialize SSH session parameters"""
        self.host = host
        self.user = user
        self.config_file = config_file
        self.port = port
        self.identity_file = identity_file
        self.forward_ssh_agent = forward_ssh_agent
        self.ssh_connection = None
        super(OpenSSHSession, self).__init__(**kwargs)

    def _connect(self):
        """Establish SSH connection using openssh_wrapper"""
        if not self.ssh_connection:
            ssh_args = []
            if self.config_file:
                ssh_args.extend(['-F', self.config_file])
            if self.identity_file:
                ssh_args.extend(['-i', self.identity_file])
            if self.forward_ssh_agent:
                ssh_args.extend(['-A'])
            if self.port != 22:
                ssh_args.extend(['-p', str(self.port)])
                
            self.ssh_connection = openssh_wrapper.SSHConnection(
                self.host,
                login=self.user,
                ssh_args=ssh_args
            )

    def _exec(self, cmd):
        """Execute command via SSH"""
        self._connect()
        if isinstance(cmd, (list, tuple)):
            cmd = shell_join(cmd)
        return self.ssh_connection.run(cmd)

    def upload_file_obj(self, file_obj, remote_path):
        """Upload file object via SCP"""
        self._connect()
        with self.ssh_connection.open_sftp() as sftp:
            sftp.putfo(file_obj, remote_path)


class Backend(CommandBaseBackend):
    def __init__(self, *args, **kwargs):
        """TODO: Implement this function"""
        super().__init__()
        self.session = OpenSSHSession(*args, **kwargs)
