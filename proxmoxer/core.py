__author__ = "Oleg Butovich"
__copyright__ = "(c) Oleg Butovich 2013-2017"
__license__ = "MIT"

# spell-checker:ignore urlunsplit

import importlib
import logging
import posixpath
from http import client as httplib
from urllib import parse as urlparse

logger = logging.getLogger(__name__)
logger.setLevel(level=logging.WARNING)


# https://metacpan.org/pod/AnyEvent::HTTP
ANYEVENT_HTTP_STATUS_CODES = {
    595: "Errors during connection establishment, proxy handshake",
    596: "Errors during TLS negotiation, request sending and header processing",
    597: "Errors during body receiving or processing",
    598: "User aborted request via on_header or on_body",
    599: "Other, usually nonretryable, errors (garbled URL etc.)",
}

SERVICES = {
    "PVE": {
        "supported_backends": ["local", "https", "openssh", "ssh_paramiko"],
        "supported_https_auths": ["password", "token"],
        "default_port": 8006,
        "token_separator": "=",
        "cli_additional_options": ["--output-format", "json"],
    },
    "PMG": {
        "supported_backends": ["local", "https", "openssh", "ssh_paramiko"],
        "supported_https_auths": ["password"],
        "default_port": 8006,
    },
    "PBS": {
        "supported_backends": ["https"],
        "supported_https_auths": ["password", "token"],
        "default_port": 8007,
        "token_separator": ":",
    },
}


def config_failure(message, *args):
    raise NotImplementedError(message.format(*args))


class ResourceException(Exception):
    """
    An Exception thrown when an Proxmox API call failed
    """

    def __init__(self, status_code, status_message, content, errors=None):
        """
        Create a new ResourceException

        :param status_code: The HTTP status code (faked by non-HTTP backends)
        :type status_code: int
        :param status_message: HTTP Status code (faked by non-HTTP backends)
        :type status_message: str
        :param content: Extended information on what went wrong
        :type content: str
        :param errors: Any specific errors that were encountered (converted to string), defaults to None
        :type errors: Optional[object], optional
        """
        self.status_code = status_code
        self.status_message = status_message
        self.content = content
        self.errors = errors
        if errors is not None:
            content += f" - {errors}"
        message = f"{status_code} {status_message}: {content}".strip()
        super().__init__(message)


class AuthenticationError(Exception):
    pass


class ProxmoxResource:

    def __init__(self, **kwargs):
        """Initialize the Proxmox resource with connection details"""
        self._store = kwargs.get('store', {})
        self._parent = kwargs.get('parent', None)
        self._path = kwargs.get('path', '')

    def __repr__(self):
        """Return string representation of the resource"""
        return f"<ProxmoxResource at {self._store.get('base_url', '')}/{self._path}>"

    def __getattr__(self, item):
        """Handle dynamic attribute access for resource navigation"""
        if item.startswith('_'):
            raise AttributeError(item)
        return ProxmoxResource(parent=self, path=self.url_join(self._path, item), store=self._store)

    def url_join(self, base, *args):
        """Join URL parts together"""
        path = posixpath.join(base, *[str(arg) for arg in args])
        return path.rstrip('/') if path.endswith('/') else path

    def __call__(self, resource_id=None):
        """Handle resource calls with optional ID"""
        if resource_id is not None:
            return ProxmoxResource(parent=self, path=self.url_join(self._path, str(resource_id)), store=self._store)
        return self

    def _request(self, method, data=None, params=None):
        """Make an API request"""
        if 'session' not in self._store:
            raise AuthenticationError("Not authenticated")
        
        url = self.url_join(self._store['base_url'], self._path)
        headers = {'Content-Type': 'application/json'}
        
        if 'CSRFPreventionToken' in self._store.get('session', {}):
            headers['CSRFPreventionToken'] = self._store['session']['CSRFPreventionToken']
        
        response = self._store['session'].request(
            method,
            url,
            data=self._store['serializer'].serialize(data) if data else None,
            params=params,
            headers=headers
        )
        
        if response.status_code >= 400:
            raise ResourceException(
                response.status_code,
                httplib.responses.get(response.status_code, 'Unknown Error'),
                response.text
            )
        
        return self._store['serializer'].deserialize(response.text)

    def get(self, *args, **params):
        """Perform a GET request"""
        if args:
            return ProxmoxResource(parent=self, path=self.url_join(self._path, *args), store=self._store)
        return self._request('GET', params=params)

    def post(self, *args, **data):
        """Perform a POST request"""
        if args:
            return ProxmoxResource(parent=self, path=self.url_join(self._path, *args), store=self._store)
        return self._request('POST', data=data)

    def put(self, *args, **data):
        """Perform a PUT request"""
        if args:
            return ProxmoxResource(parent=self, path=self.url_join(self._path, *args), store=self._store)
        return self._request('PUT', data=data)

    def delete(self, *args, **params):
        """Perform a DELETE request"""
        if args:
            return ProxmoxResource(parent=self, path=self.url_join(self._path, *args), store=self._store)
        return self._request('DELETE', params=params)

    def create(self, *args, **data):
        """Convenience method for POST (create) operations"""
        return self.post(*args, **data)

    def set(self, *args, **data):
        """Convenience method for PUT (update) operations"""
        return self.put(*args, **data)


class ProxmoxAPI(ProxmoxResource):
    def __init__(self, host=None, backend="https", service="PVE", **kwargs):
        super().__init__(**kwargs)
        service = service.upper()
        backend = backend.lower()

        # throw error for unsupported services
        if service not in SERVICES.keys():
            config_failure("{} service is not supported", service)

        # throw error for unsupported backend for service
        if backend not in SERVICES[service]["supported_backends"]:
            config_failure("{} service does not support {} backend", service, backend)

        if host is not None:
            if backend == "local":
                config_failure("{} backend does not support host keyword", backend)
            else:
                kwargs["host"] = host

        kwargs["service"] = service

        # load backend module
        self._backend = importlib.import_module(f".backends.{backend}", "proxmoxer").Backend(
            **kwargs
        )
        self._backend_name = backend

        self._store = {
            "base_url": self._backend.get_base_url(),
            "session": self._backend.get_session(),
            "serializer": self._backend.get_serializer(),
        }

    def __repr__(self):
        dest = getattr(self._backend, "target", self._store.get("base_url"))
        return f"ProxmoxAPI ({self._backend_name} backend for {dest})"

    def get_tokens(self):
        """Return the auth and csrf tokens.

        Returns (None, None) if the backend is not https using password authentication.
        """
        if self._backend_name != "https":
            return None, None

        return self._backend.get_tokens()
