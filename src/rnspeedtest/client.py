import os
import sys
import time
import RNS
import hashlib
import random
import tempfile

from .logging import *

"""
Constant to minimize how much data we are working with at once.
"""

__all__ = [
    "MAX_BYTES",
    "getHash",
    "mkTempFile",
    "Client",
]

MAX_BYTES = 50 * 1024 * 1024

def getHash(bs):
    """
    Simple hash function for checking data is the
      same across client and server. 

    Works on raw bytes and file-like objects with
      f.read(n_bytes)

    Not explicitly shared between devices though.
    """
    hasher = hashlib.sha1()
    if type(bs) is bytes:
        hasher.update(bs)
        return hasher.hexdigest()
    while (c_data := bs.read(MAX_BYTES)) is not None:
        if len(c_data) == 0:
            break
        hasher.update(c_data)
    return hasher.hexdigest()

def mkTempFile(n_bytes):
    """
    Creates a temporary file with random
    data and returns the file handle
    """
    logInfo(f"Creating temporary file file with random data: {n_bytes} bytes")
    fp = tempfile.TemporaryFile()
    total = 0
    for i in range(n_bytes // MAX_BYTES):
        fp.write(random.randbytes(MAX_BYTES))
        total += MAX_BYTES
    if total < n_bytes:
        fp.write(random.randbytes(n_bytes - total))
    fp.seek(0)
    logInfo(f"Created data with hash: {getHash(fp)}")
    # Ensure back at start for sharing
    fp.seek(0)
    return fp

class Client:
    def __init__(self, name, server_hash, server_name, config = None):
        self.name        = name
        self.server_name = server_name
        logInfo(f"Creating client to server '{server_name}' with hash: {server_hash}")
        # Setup config
        server_bytes = bytes.fromhex(server_hash)
        reticulum = RNS.Reticulum(config)
        if not RNS.Transport.has_path(server_bytes):
            logWarn("Destination not known, requesting path and waiting.")
            RNS.Transport.request_path(server_bytes)
            while not RNS.Transport.has_path(server_bytes):
                time.sleep(0.1)
        self.server_identity = RNS.Identity.recall(server_bytes)
        logInfo("Establishing link with server...")
        self.server_destination = RNS.Destination(
            self.server_identity,
            RNS.Destination.OUT,
            RNS.Destination.SINGLE,
            server_name
        )
        self.server_link = RNS.Link(self.server_destination)
        # Establish callbacks
        self.server_link.set_packet_callback(self.serverRejected)
        self.server_link.set_link_established_callback(self.onConnect)
        self.server_link.set_link_closed_callback(self.onDisconnect)
        self.server_link.set_resource_strategy(RNS.Link.ACCEPT_APP)
        self.server_link.set_resource_callback(self.downloadAvailable)
        self.server_link.set_resource_started_callback(self.downloadStarted)
        self.server_link.set_resource_concluded_callback(self.downloadEnded)
        # Flags
        self.link_ready   = False
        self.close_called = False
        self.is_init      = False
        self.dl_requested = False
        self.ul_requested = False
        self.rejected     = False
        self.dl_started   = None
        self.dl_finished  = None
        self.ul_started   = None
        self.ul_finished  = None

    def awaitConnected(self, interval = 0.1, timeout = 60):
        if self.close_called:
            raise RuntimeError("Connection has already been closed")
        s_time = time.time()
        while not self.link_ready:
            if time.time() - s_time > timeout:
                raise RuntimeError(f"Await connection timeout: {timeout}s")
            time.sleep(interval)
        return

    def onConnect(self, link):
        logInfo("Connected to server")
        self.link_ready = True

    def onDisconnect(self, link):
        if self.close_called:
            return 
        self.close()

    def close(self):
        self.close_called = True
        self.link_ready   = False
        self.server_link.teardown()
        logInfo("Connection to the server has been closed.")

    def serverRejected(self, message, packet):
        logInfo(f"Server has sent rejection packet")
        self.rejected = True
        return

    def requestDownload(self, n_bytes):
        logInfo(f"Download request: {n_bytes}")
        if self.ul_requested or self.dl_requested:
            logFail(f"Cannot handle more than 1 request simultaneously")
            return
        self.rejected     = False
        self.dl_started   = None
        self.dl_finished  = None
        self.dl_requested = True
        msg = n_bytes.to_bytes(4, 'little')
        RNS.Packet(self.server_link, msg).send()
        while (self.dl_started is None) and (not self.rejected):
            time.sleep(0.1)
        if self.rejected:
            self.dl_requested = False
            logFail(f"Server has rejected download of: {n_bytes} bytes")
            return
        logInfo(f"Download started")
        while self.dl_finished is None:
            time.sleep(0.01)
        self.dl_requested = False
        return self.dl_finished - self.dl_started

    def downloadAvailable(self, resource):
        if self.dl_started is not None:
            return True
        logInfo("Server has made download available.")
        if not self.dl_requested:
            logWarn(f"Rejecting download because none requested.")
            return False
        return True

    def downloadStarted(self, resource):
        if self.dl_started is not None:
            return
        self.dl_started = time.time()
        logInfo("Download started")
        return

    def downloadEnded(self, resource):
        self.dl_finished = time.time()
        logInfo("Download ended")
        hashstr = getHash(resource.data)
        logInfo(f"Data downloaded hash: {hashstr}")
        return

    def uploadEnded(self, resource):
        logInfo(f"Upload ended")
        self.ul_finished = time.time()

    def requestUpload(self, n_bytes):
        logInfo(f"Upload request: {n_bytes}")
        if self.ul_requested or self.dl_requested:
            logFail(f"Cannot handle more than 1 request simultaneously")
            return
        self.rejected     = False
        self.ul_finished  = None
        self.ul_requested = True
        file = mkTempFile(n_bytes)
        self.ul_started   = time.time()
        logInfo(f"Upload request sent")
        RNS.Resource(
            file,
            self.server_link,
            callback = self.uploadEnded
        )
        while (self.ul_finished is None) and (not self.rejected):
            time.sleep(0.1)
        self.ul_requested = False
        file.close()
        if self.rejected:
            logFail(f"Server has rejected upload of: {n_bytes} bytes")
            return
        return self.ul_finished - self.ul_started
