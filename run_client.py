import time

from rnspeedtest.client import Client

SERVER_HASH = None
SERVER_HASH = "5c3c22f520eb4dad33dbd964fb55f0bf"
BYTES = 500 * 1024 * 1024

def humanReadableBits(i, places = 2):
    if i < 1024:
        return f"{i:.2f}Bits"
    total = i / 1024
    if total < 1024:
        return f"{total:.{places}f}KiBits"
    total /= 1024
    if total < 1024:
        return f"{total:.{places}f}MiBits"
    total /= 1024
    return f"{total:.{places}f}GiBits"

def toRate(bytes, dtime):
    if dtime is None:
        return None
    return humanReadableBits(8 * bytes / dtime)

def main():
    if SERVER_HASH is None:
        print(f"You must define a server hash in the client script!")
        return
    client = Client(
        "myClient",
        SERVER_HASH,
        "mySpeedTestServer",
    )
    client.awaitConnected()
    dl_time = None
    ul_time = None
    try:
        dl_time = client.requestDownload(BYTES)
        ul_time = client.requestUpload(BYTES)
    except BaseException as e:
        raise e
    finally:
        client.close()
    print()
    print()
    print(f"DLrate: {toRate(BYTES, dl_time)}/s")
    print(f"ULrate: {toRate(BYTES, ul_time)}/s")

if __name__ == "__main__":
    main()
