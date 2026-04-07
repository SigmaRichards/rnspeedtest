from rnspeedtest import server

def main():
    myserver = server.Server(
        "mySpeedTestServer",
        config = None,
        announce_interval_seconds = 10.0,
        identity_path = server.DEFAULT_IDENTITY_PATH,
        max_transfer = server.MAXIMUM_ALLOWED_TRANSFER
    )
    myserver.start()

if __name__ == "__main__":
    main()
