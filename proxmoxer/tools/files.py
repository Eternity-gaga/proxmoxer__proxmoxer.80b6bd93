__author__ = "John Hollowell"
__copyright__ = "(c) John Hollowell 2023"
__license__ = "MIT"

import hashlib
import logging
import os
import sys
from enum import Enum
from pathlib import Path
from typing import Optional
from urllib.parse import urljoin, urlparse

from proxmoxer import ProxmoxResource, ResourceException
from proxmoxer.tools.tasks import Tasks

CHECKSUM_CHUNK_SIZE = 16384  # read 16k at a time while calculating the checksum for upload

logger = logging.getLogger(__name__)
logger.setLevel(level=logging.WARNING)

try:
    import requests
except ImportError:
    logger.error("Files tools requires 'requests' module\n")
    sys.exit(1)


class ChecksumInfo:
    def __init__(self, name: str, hex_size: int):
        self.name = name
        self.hex_size = hex_size

    def __str__(self):
        return self.name

    def __repr__(self):
        return f"{self.name} ({self.hex_size} digits)"


class SupportedChecksums(Enum):
    """
    An Enum of the checksum types supported by Proxmox
    """

    # ordered by preference for longer/stronger checksums first
    SHA512 = ChecksumInfo("sha512", 128)
    SHA256 = ChecksumInfo("sha256", 64)
    SHA224 = ChecksumInfo("sha224", 56)
    SHA384 = ChecksumInfo("sha384", 96)
    MD5 = ChecksumInfo("md5", 32)
    SHA1 = ChecksumInfo("sha1", 40)


class Files:
    """
    Ease-of-use tools for interacting with the uploading/downloading files
    in Proxmox VE
    """

    def __init__(self, prox: ProxmoxResource, node: str, storage: str):
        """Initialize the Files helper with Proxmox connection details"""
        self.prox = prox
        self.node = node
        self.storage = storage

    def __repr__(self):
        """Return a string representation of the Files instance"""
        return f"Files(node={self.node}, storage={self.storage})"

    def upload_local_file_to_storage(self, filename: str, do_checksum_check: bool=True, blocking_status: bool=True):
        """Upload a local file to Proxmox storage"""
        if not os.path.exists(filename):
            raise FileNotFoundError(f"Local file {filename} not found")

        filepath = Path(filename)
        filesize = os.path.getsize(filename)
        volid = f"{self.storage}:{filepath.name}"

        # Calculate checksum if requested
        checksum = None
        checksum_type = None
        if do_checksum_check:
            checksum_type = SupportedChecksums.SHA512.value.name.lower()
            checksum = self._calculate_file_checksum(filename, checksum_type)

        # Upload the file
        with open(filename, 'rb') as f:
            upload_task = self.prox.nodes(self.node).storage(self.storage).upload.post(
                content=f,
                filename=filepath.name,
                checksum=checksum,
                checksum_algorithm=checksum_type
            )

        if blocking_status:
            Tasks.blocking_status(self.prox, upload_task)

        return upload_task

    def download_file_to_storage(self, url: str, checksum: Optional[str]=None, checksum_type: Optional[str]=None, blocking_status: bool=True):
        """Download a file from URL to Proxmox storage"""
        if not url:
            raise ValueError("URL cannot be empty")

        filename = os.path.basename(urlparse(url).path)
        volid = f"{self.storage}:{filename}"

        download_task = self.prox.nodes(self.node).storage(self.storage).download_url.post(
            content=url,
            filename=filename,
            checksum=checksum,
            checksum_algorithm=checksum_type
        )

        if blocking_status:
            Tasks.blocking_status(self.prox, download_task)

        return download_task

    def get_file_info(self, url: str):
        """Get information about a file in storage"""
        filename = os.path.basename(urlparse(url).path)
        return self.prox.nodes(self.node).storage(self.storage).content.get(volume=f"{self.storage}:{filename}")

    @staticmethod
    def get_checksums_from_file_url(url: str, filename: str=None, preferred_type=SupportedChecksums.SHA512.value):
        """Try to find checksums for a file from common checksum file locations"""
        if filename is None:
            filename = os.path.basename(urlparse(url).path)

        for checksum_type in SupportedChecksums:
            # Try different methods to find checksum
            checksum = Files._get_checksum_from_sibling_file(url, checksum_type.value, filename)
            if checksum:
                return checksum_type.value.name.lower(), checksum

            checksum = Files._get_checksum_from_extension(url, checksum_type.value, filename)
            if checksum:
                return checksum_type.value.name.lower(), checksum

            checksum = Files._get_checksum_from_extension_upper(url, checksum_type.value, filename)
            if checksum:
                return checksum_type.value.name.lower(), checksum

        return None, None

    @staticmethod
    def _get_checksum_from_sibling_file(url: str, checksum_info: ChecksumInfo, filename: Optional[str]=None) -> Optional[str]:
        """Check for checksum in a sibling file named CHECKSUM or similar"""
        if filename is None:
            filename = os.path.basename(urlparse(url).path)

        sumfile_url = urljoin(url, f"{checksum_info.name.upper()}SUMS")
        return Files._get_checksum_helper(sumfile_url, filename, checksum_info)

    @staticmethod
    def _get_checksum_from_extension(url: str, checksum_info: ChecksumInfo, filename: Optional[str]=None) -> Optional[str]:
        """Check for checksum in a file with .checksum extension"""
        if filename is None:
            filename = os.path.basename(urlparse(url).path)

        sumfile_url = f"{url}.{checksum_info.name.lower()}"
        return Files._get_checksum_helper(sumfile_url, filename, checksum_info)

    @staticmethod
    def _get_checksum_from_extension_upper(url: str, checksum_info: ChecksumInfo, filename: Optional[str]=None) -> Optional[str]:
        """Check for checksum in a file with .CHECKSUM extension"""
        if filename is None:
            filename = os.path.basename(urlparse(url).path)

        sumfile_url = f"{url}.{checksum_info.name.upper()}"
        return Files._get_checksum_helper(sumfile_url, filename, checksum_info)

    @staticmethod
    def _get_checksum_helper(sumfile_url: str, filename: str, checksum_info: ChecksumInfo):
        """Helper method to download and parse checksum files"""
        try:
            response = requests.get(sumfile_url)
            response.raise_for_status()
            
            for line in response.text.splitlines():
                parts = line.strip().split()
                if len(parts) >= 2 and parts[1] == filename:
                    if len(parts[0]) == checksum_info.hex_size:
                        return parts[0]
        except requests.RequestException:
            return None
        return None

    def _calculate_file_checksum(self, filename: str, algorithm: str) -> str:
        """Calculate checksum of a local file"""
        hash_func = getattr(hashlib, algorithm)()
        
        with open(filename, 'rb') as f:
            while chunk := f.read(CHECKSUM_CHUNK_SIZE):
                hash_func.update(chunk)
                
        return hash_func.hexdigest()
