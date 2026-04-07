import os
import sys
import time
import RNS
import random
import hashlib

from .logging import *
from .client import mkTempFile, getHash

__all__ = [
    "MAXIMUM_ALLOWED_TRANSFER",
    "DEFAULT_IDENTITY_PATH",
    "Server",
    "ClientHandler"
]

MAXIMUM_ALLOWED_TRANSFER = 1024 * 1024 * 1024

DEFAULT_IDENTITY_PATH = "rnspeed.id"

class Server:
    def __init__(self, name, config = None, announce_interval_seconds = None, identity_path = DEFAULT_IDENTITY_PATH, max_transfer = MAXIMUM_ALLOWED_TRANSFER):
        # Setup params
        self.announce_interval = announce_interval_seconds
        self.max_transfer      = max_transfer
        # Ensure reticulum running
        reticulum = RNS.Reticulum(config)
        # Setup Identity and Destination
        if identity_path is None:
            logInfo(f"Identity path is none, creating single use identity.")
            self.identity = RNS.Identity()
        else:
            if os.path.isfile(identity_path):
                logInfo(f"Reloading identity from: {identity_path}")
                self.identity = RNS.Identity.from_file(identity_path)
            else:
                logInfo(f"No identity file, creating new at: {identity_path}")
                self.identity = RNS.Identity()
                self.identity.to_file(identity_path)
        self.destination = RNS.Destination(
            self.identity,
            RNS.Destination.IN,
            RNS.Destination.SINGLE,
            name
        )
        self.clients = {}
        self.last_announce = 0
        logInfo(f"Server initialized with destination: {RNS.prettyhexrep(self.destination.hash)}")

    def checkAnnounce(self):
        if self.announce_interval is None:
            return
        t_now   = time.time()
        t_since = time.time() - self.last_announce
        if t_since > self.announce_interval:
            self.destination.announce()
            self.last_announce = t_now
            logInfo(f"Sent announcement for server: {RNS.prettyhexrep(self.destination.hash)}")
        return

    def dropConnections(self):
        all_keys = list(self.clients.keys())
        for k in all_keys:
            if self.clients[k].is_down:
                cc = self.clients.pop(k)
                logInfo(f"Dropped client: {RNS.prettyhexrep(k)}")

    def start(self):
        logInfo(f"Server started")
        self.destination.set_link_established_callback(self.onConnect)
        self.destination.announce()
        while True:
            self.checkAnnounce()
            self.dropConnections()
            time.sleep(10)

    def onConnect(self, link):
        logInfo(f"Client connected: {RNS.prettyhexrep(link.hash)}")
        self.clients[link.hash] = ClientHandler(self.destination, link, self.max_transfer)


class ClientHandler:
    def __init__(self, destination, link, max_transfer):
        self.messages = 0
        # Flags
        self.is_init = False
        self.is_down = False
        self.close_called = False
        self.started = False
        # Objects
        self.max_transfer = max_transfer
        self.destination = destination
        self.link = link
        self.file = None
        # Callbacks
        self.link.set_link_closed_callback(self.onDisconnect)
        self.link.set_packet_callback(self.downloadRequested)
        self.link.set_resource_strategy(RNS.Link.ACCEPT_APP)
        self.link.set_resource_callback(self.uploadRequested)
        self.link.set_resource_started_callback(self.uploadStarted)
        self.link.set_resource_concluded_callback(self.uploadEnded)

    def prettyHash(self):
        return RNS.prettyhexrep(self.link.hash)

    def close(self):
        logInfo(f"Tearing down connection: {self.prettyHash()}")
        self.close_called = True
        self.link.teardown()
        self.is_down = True

    def onDisconnect(self, link):
        if self.close_called:
            return
        self.close()

    def rejectRequest(self):
        logInfo(f"{self.prettyHash()}: Sending rejection packet")
        RNS.Packet(self.link, b'\x00').send()

    def uploadRequested(self, resource):
        if self.started:
            return True
        logInfo(f"{self.prettyHash()}: Upload request")
        if self.is_init:
            logFail(f"{self.prettyHash()}: Client requested upload while already processing. Ignoring")
            return False
        n_bytes = resource.get_data_size()
        if n_bytes < self.max_transfer:
            logInfo(f"{self.prettyHash()}: Client requested upload of: {n_bytes}")
            self.is_init = True
            return True
        logFail(f"{self.prettyHash()}: Client upload request larger than maximum")
        logFail(f"{self.prettyHash()}:  - requested: {n_bytes}")
        logFail(f"{self.prettyHash()}:  - maximum:   {self.max_transfer}")
        self.rejectRequest()
        return False

    def uploadStarted(self, resource):
        if self.started:
            return
        logInfo(f"{self.prettyHash()}: Upload started")
        self.started = True

    def uploadEnded(self, resource):
        self.started = False
        self.is_init = False
        logInfo(f"{self.prettyHash()}: Upload finished")
        hashstr = getHash(resource.data)
        logInfo(f"{self.prettyHash()}: Data hash {hashstr}")

    def clientDownloaded(self, resource):
        self.is_init = False
        self.file.close()
        logInfo(f"{self.prettyHash()}: Download finished")

    def downloadRequested(self, message, packet):
        if self.is_init:
            logFail(f"{self.prettyHash()}: Client requested download while already processing. Ignoring")
        n_bytes = int.from_bytes(message, byteorder = 'little')
        if n_bytes < self.max_transfer:
            self.is_init = True
            logInfo(f"{self.prettyHash()}: Client requests download of: {n_bytes}")
            self.file = mkTempFile(n_bytes)
            RNS.Resource(
                self.file,
                self.link,
                callback = self.clientDownloaded
            )
        else:
            logFail(f"{self.prettyHash()}: Client download request larger than maximum")
            logFail(f"{self.prettyHash()}:  - requested: {n_bytes}")
            logFail(f"{self.prettyHash()}:  - maximum:   {self.max_transfer}")
            self.rejectRequest()
