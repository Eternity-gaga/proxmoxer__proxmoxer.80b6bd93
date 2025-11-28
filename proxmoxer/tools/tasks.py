__author__ = "John Hollowell"
__copyright__ = "(c) John Hollowell 2022"
__license__ = "MIT"

import time


class Tasks:
    """
    Ease-of-use tools for interacting with the tasks endpoints
    in the Proxmox API.
    """

    @staticmethod
    def blocking_status(prox, task_id, timeout=300, polling_interval=1):
        """
        Turns getting the status of a Proxmox task into a blocking call
        by polling the API until the task completes

        :param prox: The Proxmox object used to query for status
        :type prox: ProxmoxAPI
        :param task_id: the UPID of the task
        :type task_id: str
        :param timeout: If the task does not complete in this time (in seconds) return None, defaults to 300
        :type timeout: int, optional
        :param polling_interval: the time to wait between checking for status updates, defaults to 1
        :type polling_interval: float, optional
        :return: the status of the task
        :rtype: dict
        """
        start_time = time.time()
        while time.time() - start_time < timeout:
            status = prox.nodes(task_id.split(':')[1]).tasks(task_id).status.get()
            if status.get('status') != 'running':
                return status
            time.sleep(polling_interval)
        return None

    @staticmethod
    def decode_upid(upid):
        """
        Decodes the sections of a UPID into separate fields

        :param upid: a UPID string
        :type upid: str
        :return: The decoded information from the UPID
        :rtype: dict
        """
        if not upid.startswith('UPID:'):
            return {}
        
        parts = upid.split(':')
        if len(parts) < 7:
            return {}
            
        return {
            'hostname': parts[1],
            'pid': parts[2],
            'starttime': parts[3],
            'type': parts[4],
            'user': parts[5],
            'description': ':'.join(parts[6:])  # in case description contains colons
        }

    @staticmethod
    def decode_log(log_list):
        """
        Takes in a task's log data and returns a multiline string representation

        :param log_list: The log formatting returned by the Proxmox API
        :type log_list: list of dicts
        :return: a multiline string of the log
        :rtype: str
        """
        log_lines = []
        for entry in log_list:
            line = f"{entry.get('t', '')}: {entry.get('n', '')}"
            log_lines.append(line)
        return '\n'.join(log_lines)
